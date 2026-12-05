"""RAG checker: retrieval quality, citation verification, look-alike review."""
import yaml

from app.config import RULES_PATH
from app.rag.store import ItemIndex, retriever

RULES = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def top(q, **kw):
    h = retriever().search(q, k=1, kinds=("text",), **kw)[0].chunk
    return h["doc_id"], h["page_start"]


def test_retrieval_finds_the_right_clause():
    assert top("final authorization within three hours of discharge") == ("MC_HEALTH_2024", 9)
    assert top("documents to be submitted reimbursement claim")[1] == 128
    assert top("onboard hospitals on National Health Claims Exchange") == ("MC_HEALTH_2024", 13)


def test_search_is_deterministic():
    a = [h.chunk["id"] for h in retriever().search("cashless authorization one hour", k=10)]
    b = [h.chunk["id"] for h in retriever().search("cashless authorization one hour", k=10)]
    assert a == b and a


def test_every_rule_quote_is_verbatim_in_the_source_pdf():
    r = retriever()
    for sec in ("tat_rules", "claim_rules"):
        for rule in RULES[sec]:
            v = r.verify_quote(rule["source"]["doc"], rule["quote"])
            assert v["verified"], (rule["id"], v["missing"])
            assert rule["source"]["page"] in v["pages"], (rule["id"], v["pages"])
    for d in RULES["required_documents"]["documents"]:
        assert r.verify_quote("MC_STD_2020", d["irdai_text"])["verified"], d["id"]
    for lst in RULES["non_payable_lists"]:
        for it in lst["items"]:
            assert r.verify_quote("MC_STD_2020", it["item"])["verified"], (lst["list"], it["item"])


def test_fabricated_quote_is_rejected():
    v = retriever().verify_quote("MC_HEALTH_2024", "Insurer shall grant final authorization within thirty minutes")
    assert v["verified"] is False and v["missing"]


def test_lookalike_items_are_suggested_not_decided():
    idx = ItemIndex(RULES["non_payable_lists"])
    assert idx.suggest("Abdominal belt (post-op)")[0]["item"] == "ABDOMINAL BINDER"
    assert idx.suggest("Disposable bed sheet")[0]["item"] == "CLEAN SHEET"
    assert idx.suggest("Pharmacy - drugs dispensed") == []
