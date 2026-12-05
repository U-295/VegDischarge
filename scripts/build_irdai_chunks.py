"""Build RAG chunks from the IRDAI PDFs + the curated rule file.

Output: rag/chunks/irdai_chunks.jsonl, one JSON object per line:
  kind      "rule"  -> one chunk per rule in rules/irdai.yaml (verbatim quote, exact citation)
            "text"  -> paragraph-aware chunks of the full PDF text (for open-ended lookup)
  doc_id, title, ref, page_start, page_end, clause, rule_ids, text

The rules engine never reads these; they only feed citations in the audit diff.
Run from the project root:  python scripts/build_irdai_chunks.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules" / "irdai.yaml"
OUT = ROOT / "rag" / "chunks" / "irdai_chunks.jsonl"
PAGES_OUT = ROOT / "rag" / "corpus" / "irdai_pages.jsonl"

MAX_CHARS = 1200   # target chunk size
MIN_CHARS = 200    # merge blocks smaller than this into the next one

PAGE_FOOTER = re.compile(r"^\s*Page \d+ of \d+\s*$", re.M)
# a new block starts at blank lines or at clause markers like "16)", "a.", "(iv)", "9.2"
BLOCK_SPLIT = re.compile(r"\n\s*\n|\n(?=\s*(?:\d{1,2}\)|\(?[a-z]\)|[a-z]\.\s|\(?[ivx]+\)|\d+\.\d+\s))")


def clean(text: str) -> str:
    text = PAGE_FOOTER.sub("", text)
    text = text.replace("’", "'").replace("–", "-")
    return re.sub(r"[ \t]+", " ", text).strip()


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def rule_chunks(rules: dict) -> list[dict]:
    srcs = rules["sources"]
    out = []

    def add(rid, name, src, quote):
        doc = srcs[src["doc"]]
        page = src.get("page") or src.get("pages", [None])[0]
        out.append({
            "id": f"rule:{rid}", "kind": "rule", "doc_id": src["doc"],
            "title": doc["title"], "ref": doc.get("ref"),
            "page_start": page, "page_end": page, "clause": src["clause"],
            "rule_ids": [rid], "text": f"{name}. {quote.strip()}",
        })

    for section in ("tat_rules", "claim_rules"):
        for r in rules[section]:
            add(r["id"], r["name"], r["source"], r["quote"])

    rd = rules["required_documents"]
    docs = "; ".join(d["name"] + (f" (when {d['when']})" if d["when"] != "always" else "")
                     for d in rd["documents"])
    add("IRDAI-DOC-LIST", "Documents required with a claim", rd["source"], docs)

    for lst in rules["non_payable_lists"]:
        items = ", ".join(i["item"] for i in lst["items"])
        add(f"IRDAI-NPI-{lst['list']}", f"List {lst['list']} - {lst['title']} ({lst['verdict']})",
            lst["source"], items)
    return out


def text_chunks(doc_id: str, meta: dict, rules_by_page: dict) -> list[dict]:
    reader = PdfReader(ROOT / meta["file"])
    blocks: list[tuple[int, str]] = []
    for pno, page in enumerate(reader.pages, 1):
        for b in BLOCK_SPLIT.split(clean(page.extract_text() or "")):
            b = re.sub(r"\s*\n\s*", " ", b).strip()
            # tables come out as one long block: cut it at sentence / item boundaries
            while len(b) > MAX_CHARS:
                cut = max(b.rfind(". ", 0, MAX_CHARS), b.rfind("; ", 0, MAX_CHARS), b.rfind(" ", 0, MAX_CHARS))
                cut = cut + 1 if cut > MIN_CHARS else MAX_CHARS
                blocks.append((pno, b[:cut].strip()))
                b = b[cut:].strip()
            if b:
                blocks.append((pno, b))

    chunks, buf, start, end = [], [], None, None

    def flush():
        nonlocal buf, start
        if not buf:
            return
        text = " ".join(buf)
        rid = sorted({r for p in range(start, end + 1) for r, q in rules_by_page.get((doc_id, p), [])
                      if q in norm(text)})
        chunks.append({
            "id": f"{doc_id}:p{start}-{end}:{len(chunks)}", "kind": "text", "doc_id": doc_id,
            "title": meta["title"], "ref": meta.get("ref"),
            "page_start": start, "page_end": end, "clause": None, "rule_ids": rid, "text": text,
        })
        buf = []

    for pno, b in blocks:
        size = sum(len(x) for x in buf)
        if buf and size + len(b) > MAX_CHARS and size >= MIN_CHARS:
            last = buf[-1]
            flush()
            buf, start = [last], end   # one-block overlap keeps clauses intact across chunks
        if not buf:
            start = pno
        buf.append(b)
        end = pno
    flush()
    return chunks


def main() -> None:
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))

    # (doc, page) -> [(rule_id, first words of quote)] so text chunks can link back to rules
    rules_by_page: dict = {}
    for section in ("tat_rules", "claim_rules"):
        for r in rules[section]:
            key = (r["source"]["doc"], r["source"]["page"])
            rules_by_page.setdefault(key, []).append((r["id"], norm(r["quote"])[:40]))

    chunks = rule_chunks(rules)
    PAGES_OUT.parent.mkdir(parents=True, exist_ok=True)
    with PAGES_OUT.open("w", encoding="utf-8") as pf:
        for doc_id, meta in rules["sources"].items():
            if not meta.get("file"):
                continue
            chunks += text_chunks(doc_id, meta, rules_by_page)
            # full page text: lets the citation verifier prove every quote exists in the source PDF
            for pno, page in enumerate(PdfReader(ROOT / meta["file"]).pages, 1):
                pf.write(json.dumps({"doc_id": doc_id, "page": pno, "text": clean(page.extract_text() or "")},
                                    ensure_ascii=False) + "\n")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    by_doc: dict = {}
    for c in chunks:
        by_doc[(c["kind"], c["doc_id"])] = by_doc.get((c["kind"], c["doc_id"]), 0) + 1
    print(f"wrote {len(chunks)} chunks -> {OUT.relative_to(ROOT)}")
    for (kind, doc), n in sorted(by_doc.items()):
        print(f"  {kind:5} {doc:22} {n}")


if __name__ == "__main__":
    main()
