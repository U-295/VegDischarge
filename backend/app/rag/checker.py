"""The "checker" half of maker-checker.

The rules engine (maker) has already decided every verdict. The checker:
  * verifies each citation's quote word-for-word against the source PDF text,
  * attaches the top retrieved clause chunks as evidence for the auditor,
  * flags bill lines the exact matcher missed but that resemble an IRDAI list item
    (severity "review": a human decides, nothing is auto-changed, the claim is not blocked).
"""
from __future__ import annotations

from typing import Any

from .store import ItemIndex, retriever

REVIEW_CATEGORIES = {"consumable", "misc"}
_item_index: ItemIndex | None = None


def _items(rules: dict[str, Any]) -> ItemIndex:
    global _item_index
    if _item_index is None:
        _item_index = ItemIndex(rules["non_payable_lists"])
    return _item_index


def enrich_findings(findings: list[dict[str, Any]], k: int = 2) -> dict[str, int]:
    r = retriever()
    verified = 0
    for f in findings:
        cit = f.get("citation")
        if not cit or not cit.get("doc_id"):
            continue
        v = r.verify_quote(cit["doc_id"], cit["quote"])
        cit["verified"] = v["verified"]
        cit["verified_pages"] = v["pages"]
        verified += v["verified"]
        # query on the cited text only; keep hits within 60% of the best so weak matches don't pose as evidence
        hits = r.search(cit["quote"], k=k + 2, doc_ids=[cit["doc_id"]], kinds=("text",))
        best = hits[0].score if hits else 0
        strong = [h for h in hits if h.score >= 0.6 * best]
        on_page = set(v["pages"])  # chunks from the page where the quote was verified come first
        strong.sort(key=lambda h: (not on_page & set(range(h.chunk["page_start"], h.chunk["page_end"] + 1)),
                                   -h.score, h.chunk["id"]))
        cit["evidence"] = [h.out(360) for h in strong[:k]]
    return {"citations": sum(1 for f in findings if f.get("citation")), "verified": verified}


def review_unmatched(lines: list[dict[str, Any]], rules: dict[str, Any], cite) -> list[dict[str, Any]]:
    out = []
    for line in lines:
        if line.get("category") not in REVIEW_CATEGORIES or line["amount"] <= 0:
            continue
        sugg = _items(rules).suggest(line["description"])
        if not sugg:
            continue
        top = sugg[0]
        out.append({
            "rule_id": f"RAG-REVIEW-NPI-{top['list']}", "severity": "review", "auto_fixed": False,
            "line_code": line["code"], "amount": line["amount"],
            "message": f"'{line['description']}' has no exact IRDAI match but resembles List {top['list']} "
                       f"item '{top['item']}' (#{top['n']}). Billing to confirm before it goes in the claim.",
            "action": "Human review: keep in claim, or reclassify as patient-payable / subsumed.",
            "suggestions": sugg,
            "citation": cite(top["source"], top["item"]),
        })
    return out
