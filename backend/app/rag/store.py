"""Deterministic retrieval over the indexed IRDAI corpus.

Three jobs, none of which can change an audit verdict:
  1. search()        BM25 over clause chunks, for evidence and the "Ask the rulebook" search
  2. verify_quote()  proves a cited quote really occurs in the source PDF text (anti-hallucination)
  3. suggest_items() fuzzy lookup of unmatched bill lines against the IRDAI item lists (human review only)

BM25 is used on purpose: same query -> same ranking, no model download, and it does well
on regulatory text where exact terms ("three hours", "itemized") matter. The `Retriever`
interface leaves room for a pgvector/embedding backend later.
"""
from __future__ import annotations

import bisect
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..config import PROJECT_DIR

CHUNKS_PATH = PROJECT_DIR / "rag" / "chunks" / "irdai_chunks.jsonl"
PAGES_PATH = PROJECT_DIR / "rag" / "corpus" / "irdai_pages.jsonl"

# Superseded sources rank lower so current law surfaces first (GL_STD_2016 -> MC_STD_2020).
DOC_WEIGHT = {"GL_STD_2016": 0.8}

STOPWORDS = set("""
a an and are as at be by for from has have if in into is it its of on or shall such that the their them
then there these this to was were which will with within any all other than per under where whether
charge charges post op pre no not may be
""".split())


def stem(tok: str) -> str:
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


def squash(text: str) -> str:
    """Alphanumerics only: immune to PDF line breaks, hyphenation and spacing quirks."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = sum(self.len) / max(len(docs), 1)
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log((n - f + 0.5) / (f + 0.5) + 1) for t, f in df.items()}

    def score(self, query: list[str], i: int) -> float:
        tf, dl, s = self.tf[i], self.len[i], 0.0
        for t in set(query):
            if t in tf:
                f = tf[t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avg))
        return s


@dataclass(frozen=True)
class Hit:
    chunk: dict[str, Any]
    score: float

    def out(self, snippet_chars: int = 420) -> dict[str, Any]:
        c = self.chunk
        return {"chunk_id": c["id"], "kind": c["kind"], "doc_id": c["doc_id"], "doc": c["title"], "ref": c.get("ref"),
                "page_start": c["page_start"], "page_end": c["page_end"], "clause": c.get("clause"),
                "rule_ids": c.get("rule_ids", []), "score": round(self.score, 3),
                "snippet": c["text"][:snippet_chars] + ("…" if len(c["text"]) > snippet_chars else "")}


class Retriever:
    def __init__(self, chunks_path: Path = CHUNKS_PATH, pages_path: Path = PAGES_PATH):
        self.chunks = [json.loads(l) for l in chunks_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.bm25 = BM25([tokenize(c["text"]) for c in self.chunks])

        # per-document squashed full text + page offsets for quote verification
        pages: dict[str, list[tuple[int, str]]] = {}
        for line in pages_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                p = json.loads(line)
                pages.setdefault(p["doc_id"], []).append((p["page"], squash(p["text"])))
        self.doc_text: dict[str, str] = {}
        self.page_index: dict[str, tuple[list[int], list[int]]] = {}
        for doc, plist in pages.items():
            plist.sort()
            offsets, nums, buf, pos = [], [], [], 0
            for num, txt in plist:
                offsets.append(pos)
                nums.append(num)
                buf.append(txt)
                pos += len(txt)
            self.doc_text[doc] = "".join(buf)
            self.page_index[doc] = (offsets, nums)

    # 1) search ─────────────────────────────────────────────────────────
    def search(self, query: str, k: int = 5, doc_ids: list[str] | None = None,
               kinds: tuple[str, ...] = ("text", "rule")) -> list[Hit]:
        q = tokenize(query)
        if not q:
            return []
        hits = []
        for i, c in enumerate(self.chunks):
            if c["kind"] not in kinds or (doc_ids and c["doc_id"] not in doc_ids):
                continue
            s = self.bm25.score(q, i) * DOC_WEIGHT.get(c["doc_id"], 1.0)
            if s > 0:
                hits.append(Hit(c, s))
        hits.sort(key=lambda h: (-h.score, h.chunk["id"]))   # deterministic tie-break
        return hits[:k]

    # 2) verify ─────────────────────────────────────────────────────────
    def verify_quote(self, doc_id: str, quote: str) -> dict[str, Any]:
        text = self.doc_text.get(doc_id)
        if text is None:
            return {"verified": False, "reason": f"document {doc_id} not indexed", "pages": []}
        segments = [squash(s) for s in re.split(r"\.\.\.|…", quote)]
        segments = [s for s in segments if len(s) >= 4]
        offsets, nums = self.page_index[doc_id]
        pages, missing = [], []
        for seg in segments:
            i = text.find(seg)
            if i < 0:
                missing.append(seg[:40])
            else:
                pages.append(nums[bisect.bisect_right(offsets, i) - 1])
        return {"verified": bool(segments) and not missing, "pages": sorted(set(pages)),
                "segments": len(segments), "missing": missing}


@lru_cache(maxsize=1)
def retriever() -> Retriever:
    return Retriever()


# 3) fuzzy item suggestions ────────────────────────────────────────────
class ItemIndex:
    """BM25 over IRDAI list items (+ our aliases): flags bill lines the exact matcher missed."""

    def __init__(self, lists: list[dict[str, Any]]):
        self.items = [(lst, it) for lst in lists for it in lst["items"]]
        self.bm25 = BM25([tokenize(" ".join([it["item"], *it.get("aliases", [])])) for _, it in self.items])

    def suggest(self, description: str, k: int = 2, min_score: float = 2.0) -> list[dict[str, Any]]:
        q = tokenize(description)
        scored = [(self.bm25.score(q, i), i) for i in range(len(self.items))]
        scored = sorted((s, i) for s, i in scored if s >= min_score)
        scored.sort(key=lambda t: (-t[0], t[1]))
        out = []
        for s, i in scored[:k]:
            lst, it = self.items[i]
            out.append({"list": lst["list"], "verdict": lst["verdict"], "item": it["item"], "n": it["n"],
                        "score": round(s, 3), "source": lst["source"]})
        return out


# 4) show ──────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _raw_pages() -> dict[str, dict[int, str]]:
    out: dict[str, dict[int, str]] = {}
    with open(PAGES_PATH, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                p = json.loads(line)
                out.setdefault(p["doc_id"], {})[p["page"]] = p["text"]
    return out


def _squash_map(text: str) -> tuple[str, list[int]]:
    """squash() plus, for every kept character, its offset in the original text."""
    keep, idx = [], []
    for i, ch in enumerate(text):
        for c in ch.lower():
            if "a" <= c <= "z" or "0" <= c <= "9":
                keep.append(c)
                idx.append(i)
    return "".join(keep), idx


def page_view(doc_id: str, page: int, quote: str | None = None) -> dict[str, Any] | None:
    """Original page text with the quote's spans marked: what the judge sees when a citation is clicked.

    Matching uses the same squash() as verify_quote, then maps back to original offsets, so line
    breaks and hyphenation in the PDF text never stop a highlight. A quote that runs over a page
    break is highlighted on both pages (longest prefix at the end / suffix at the start, >= 12 chars).
    """
    pages = _raw_pages().get(doc_id)
    if not pages or page not in pages:
        return None
    text = pages[page]
    s, idx = _squash_map(text)
    spans: list[tuple[int, int]] = []
    if quote:
        for seg in (squash(x) for x in re.split(r"\.\.\.|…", quote)):
            if len(seg) < 4:
                continue
            j = s.find(seg)
            if j >= 0:
                spans.append((idx[j], idx[j + len(seg) - 1] + 1))
                continue
            for k in range(len(seg) - 1, 11, -1):   # quote continues on the next page
                if s.endswith(seg[:k]):
                    spans.append((idx[len(s) - k], len(text)))
                    break
            else:
                for k in range(len(seg) - 1, 11, -1):   # quote started on the previous page
                    if s.startswith(seg[-k:]):
                        spans.append((idx[0], idx[k - 1] + 1))
                        break
    spans.sort()
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    nums = sorted(pages)
    return {"doc_id": doc_id, "page": page, "first_page": nums[0], "last_page": nums[-1],
            "text": text, "highlights": merged, "found": bool(merged)}
