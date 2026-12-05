"""Agent 2: pre-submission maker-checker audit.

Deterministic rules engine over rules/irdai.yaml decides every finding.
Each finding carries a verbatim citation from the rule file. The RAG checker
(app/rag/checker.py) then verifies every quote against the source PDF text, attaches
retrieved clause evidence, and flags look-alike items for human review.
It never changes a verdict.
"""
from __future__ import annotations

import re
import time
from functools import lru_cache
from typing import Any

import yaml

from ..config import RULES_PATH
from ..rag import checker
from . import ai

KYC_THRESHOLD = 100_000


@lru_cache(maxsize=1)
def rules() -> dict[str, Any]:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def _norm(s: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", s.lower()).strip() + " "


@lru_cache(maxsize=1)
def _npi_index() -> list[tuple[str, dict, dict]]:
    """(normalised phrase, list meta, item) sorted longest-first so the most specific match wins."""
    idx = []
    for lst in rules()["non_payable_lists"]:
        for item in lst["items"]:
            for phrase in [item["item"], *item.get("aliases", [])]:
                p = _norm(re.sub(r"\(.*?\)|\[.*?\]", "", phrase))
                if p.strip():
                    idx.append((p, lst, item))
    idx.sort(key=lambda t: -len(t[0]))
    return idx


def match_non_payable(description: str):
    s = _norm(description)
    for phrase, lst, item in _npi_index():
        if phrase in s:
            return lst, item
    return None


def _rule(rule_id: str) -> dict[str, Any] | None:
    r = rules()
    for section in ("tat_rules", "claim_rules"):
        for x in r[section]:
            if x["id"] == rule_id:
                return x
    return None


def cite(source: dict[str, Any], quote: str) -> dict[str, Any]:
    doc = rules()["sources"][source["doc"]]
    page = source.get("page") or (source.get("pages") or [None])[0]
    return {"doc_id": source["doc"], "doc": doc["title"], "ref": doc.get("ref"), "clause": source["clause"],
            "page": page, "quote": quote}


def _reclassified(line: dict[str, Any]):
    """A human accepted a (verified) look-alike suggestion for this line during the fix step."""
    rc = line.get("reclass")
    if not rc:
        return None
    for lst in rules()["non_payable_lists"]:
        if lst["list"] == rc["list"]:
            for item in lst["items"]:
                if item["n"] == rc["n"]:
                    return lst, item
    return None


def _doc_present(attachments, type_: str, test_code: str | None = None) -> bool:
    return any(a["type"] == type_ and (test_code is None or a.get("test_code") == test_code) for a in attachments)


def run_audit(case, invoice: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    r = rules()
    findings: list[dict[str, Any]] = []
    insurer_lines, patient_lines, absorbed_lines = [], [], []

    # 1) Non-payable / subsumed items  (MC_STD_2020 Annexure I + para 2)
    for line in invoice["lines"]:
        m = _reclassified(line) or (match_non_payable(line["description"]) if line["amount"] > 0 else None)
        if not m:
            insurer_lines.append(line)
            continue
        lst, item = m
        if lst["list"] == "I":
            patient_lines.append(line)
            action = "Moved to patient-payable (optional item; payable only with an add-on cover)."
        else:
            absorbed_lines.append(line)
            target = {"II": "room", "III": "procedure", "IV": "treatment"}[lst["list"]]
            action = f"Removed from claim: must be absorbed into {target} charges, not billed separately."
        rc = line.get("reclass")
        findings.append({
            "rule_id": f"IRDAI-NPI-{lst['list']}", "severity": "warn", "auto_fixed": True,
            "line_code": line["code"], "amount": line["amount"], "reclassified": bool(rc),
            "message": (f"'{line['description']}' reclassified by {rc.get('by', 'Billing')} as IRDAI List {lst['list']} item "
                        f"'{item['item']}' (#{item['n']}), on a verified AI suggestion." if rc else
                        f"'{line['description']}' matches IRDAI List {lst['list']} item '{item['item']}' (#{item['n']})."),
            "action": action,
            "citation": cite(lst["source"] | {"clause": f"{lst['source']['clause']} ({lst['title']}), item {item['n']}"},
                             item["item"]),
        })
    if absorbed_lines:
        rule = _rule("IRDAI-CLM-004")
        findings.append({"rule_id": rule["id"], "severity": "info", "auto_fixed": True,
                         "message": f"{len(absorbed_lines)} subsumed line(s) stripped from the claim.",
                         "citation": cite(rule["source"], rule["quote"])})

    # 2) Required documents (MC_STD_2020 Annexure 1, 9.2 - adapted for cashless)
    rd = r["required_documents"]
    claim_amount = round(sum(l["amount"] for l in insurer_lines), 2)
    has_implant = any(l["category"] == "implant" for l in invoice["lines"])
    conditions = {
        "DOC-CLAIM-FORM": ("claim_form", True), "DOC-PHOTO-ID": ("photo_id", True),
        "DOC-ADMIT-RX": ("admission_rx", True), "DOC-DISCH-SUMMARY": ("discharge_summary", True),
        "DOC-ITEMIZED-BILL": (None, True),  # generated by billing itself
        "DOC-OT-NOTES": ("ot_notes", case.is_surgical),
        "DOC-IMPLANT-INV": ("implant_invoice", has_implant),
        "DOC-MLR-FIR": ("mlr_fir", case.is_medico_legal),
        "DOC-KYC": ("kyc", claim_amount > KYC_THRESHOLD),
    }
    for d in rd["documents"]:
        if d["id"] not in conditions:
            continue
        att_type, needed = conditions[d["id"]]
        if needed and att_type and not _doc_present(case.attachments, att_type):
            findings.append({
                "rule_id": d["id"], "severity": "block", "auto_fixed": False,
                "missing_doc": {"type": att_type}, "message": f"Missing required document: {d['name']}.",
                "action": "Attach the document before submission.",
                "citation": cite(rd["source"], d["irdai_text"]),
            })

    # 3) Every billed investigation needs its report (demo rule AUDIT-DOC-INV-001)
    demo = rd["demo_rule"]
    for line in invoice["lines"]:
        code = line.get("test_code")
        if line["category"] == "investigation" and code and not _doc_present(case.attachments, "investigation_report", code):
            findings.append({
                "rule_id": demo["id"], "severity": "block", "auto_fixed": False,
                "line_code": line["code"], "amount": line["amount"],
                "missing_doc": {"type": "investigation_report", "test_code": code},
                "message": f"'{line['description']}' is billed but its report is not attached.",
                "action": "Attach the lab report, or remove the line from the bill.",
                "citation": cite(rd["source"], next(d["irdai_text"] for d in rd["documents"]
                                                    if d["id"] == "DOC-INVESTIGATIONS")),
            })

    # 4) RAG checker: look-alike items the exact matcher missed -> human review (never blocks)
    findings.extend(checker.review_unmatched(insurer_lines, r, cite))

    # 5) Payer routing
    if case.payer_type == "pmjay":
        findings.append({
            "rule_id": "PMJAY-HBP-PENDING", "severity": "info", "auto_fixed": False,
            "message": "PM-JAY claim: HBP package-inclusion rules are not loaded yet; IRDAI document checks applied.",
            "citation": None,
        })

    # 6) RAG checker: verify every quote against the source PDF + attach retrieved evidence
    rag_stats = checker.enrich_findings(findings)
    rules_ms = round((time.perf_counter() - t0) * 1000, 2)

    # 7) AI agent: propose a classification for each look-alike, with a quote the checker verifies.
    #    Proposals never change the verdict; billing applies one explicitly in the fix step.
    t1 = time.perf_counter()
    by_code = {l["code"]: l for l in invoice["lines"]}
    for f in findings:
        if f["severity"] == "review" and f.get("line_code") in by_code:
            f["ai"] = ai.triage_lookalike(f, by_code[f["line_code"]], r)
    ai_ms = round((time.perf_counter() - t1) * 1000, 2)
    proposals = [f["ai"] for f in findings if f.get("ai")]

    blocking = [f for f in findings if f["severity"] == "block"]
    patient_amt = round(sum(l["amount"] for l in patient_lines), 2)
    absorbed_amt = round(sum(l["amount"] for l in absorbed_lines), 2)
    return {
        "passed": not blocking,
        "findings": findings,
        "clean_invoice": {
            "insurer_lines": insurer_lines, "patient_lines": patient_lines, "removed_lines": absorbed_lines,
            "claim_amount": claim_amount, "patient_payable": patient_amt, "removed_amount": absorbed_amt,
        },
        "summary": {"blocking": len(blocking), "warnings": sum(f["severity"] == "warn" for f in findings),
                    "reviews": sum(f["severity"] == "review" for f in findings),
                    "citations": rag_stats["citations"], "citations_verified": rag_stats["verified"],
                    "ai_proposals": len(proposals), "ai_verified": sum(p["verified"] for p in proposals),
                    "ai_source": next((p["source"] for p in proposals if p["source"] == "llm"), "rules" if proposals else None),
                    "ai_ms": ai_ms,
                    "claim_amount": claim_amount, "patient_payable": patient_amt, "removed_amount": absorbed_amt},
        "duration_ms": rules_ms,  # rules + RAG check; the optional LLM step is timed separately (summary.ai_ms)
    }
