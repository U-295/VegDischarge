"""AI agents: the LLM output is only ever a checked proposal. The model is stubbed; no network."""
from types import SimpleNamespace

import pytest

from app.agents import ai
from app.agents.audit import rules

BINDER = {"list": "II", "verdict": "subsumed", "item": "ABDOMINAL BINDER", "n": 0, "score": 5.1, "source": None}


@pytest.fixture(autouse=True)
def clear_caches():
    ai._triage_cache.clear()
    ai._explain_cache.clear()


def _binder():
    for lst in rules()["non_payable_lists"]:
        for it in lst["items"]:
            if it["item"] == "ABDOMINAL BINDER":
                return {**BINDER, "list": lst["list"], "verdict": lst["verdict"], "n": it["n"], "source": lst["source"]}
    raise AssertionError("ABDOMINAL BINDER missing from rulebook")


LINE = {"code": "CON-ABB", "description": "Abdominal belt (post-op)", "category": "consumable", "amount": 850}


def stub(monkeypatch, data):
    monkeypatch.setattr(ai, "chat_json", lambda *a, **k: (data, {"source": "llm", "model": "stub", "latency_ms": 5, "error": None}))


def test_triage_fallback_is_verified_and_applicable():
    b = _binder()
    out = ai.triage_lookalike({"suggestions": [b]}, LINE, rules())
    assert out["source"] == "rules" and out["verified"] and out["applicable"]
    assert out["list"] == b["list"] and out["n"] == b["n"]


def test_triage_llm_verified_quote(monkeypatch):
    b = _binder()
    stub(monkeypatch, {"decision": "subsumed", "list": b["list"], "item_n": b["n"], "quote": "ABDOMINAL BINDER",
                       "reasoning": "A post-op belt is an abdominal binder.", "confidence": "high"})
    out = ai.triage_lookalike({"suggestions": [b]}, LINE, rules())
    assert out["source"] == "llm" and out["verified"] and out["applicable"]


def test_triage_llm_hallucinated_quote_cannot_be_applied(monkeypatch):
    b = _binder()
    stub(monkeypatch, {"decision": "subsumed", "list": b["list"], "item_n": b["n"],
                       "quote": "Belts of every kind are always payable by the insurer",
                       "reasoning": "made up", "confidence": "high"})
    out = ai.triage_lookalike({"suggestions": [b]}, LINE, rules())
    assert out["source"] == "llm" and not out["verified"] and not out["applicable"]


def test_triage_llm_off_list_choice_falls_back(monkeypatch):
    b = _binder()
    stub(monkeypatch, {"decision": "patient_payable", "list": "I", "item_n": 9999, "quote": "x",
                       "reasoning": "", "confidence": "low"})
    out = ai.triage_lookalike({"suggestions": [b]}, LINE, rules())
    assert out["source"] == "rules" and out["n"] == b["n"]


def _case():
    return SimpleNamespace(id="C-T", patient_name="Test", payer_name="Star Health", diagnosis="Gallstones",
                           procedure="Lap chole", attachments=[{"type": "claim_form"}],
                           final_invoice={"lines": [{"code": "LAB-LFT", "description": "LFT - Liver Function Test", "test_code": "LFT"},
                                                    {"code": "RAD-CXR", "description": "Chest X-ray", "test_code": "CXR"}]})


def test_query_fallback_maps_keywords():
    q = ai.interpret_query("Please share LFT report, X-ray film and justify ICU stay. Also KYC.", _case())
    docs = {(t["doc_type"], t["test_code"]) for t in q["tasks"]}
    assert ("investigation_report", "LFT") in docs and ("investigation_report", "CXR") in docs
    assert ("kyc", None) in docs and ("clinical_note", None) in docs
    assert q["source"] == "rules"


def test_query_llm_cannot_invent_tests(monkeypatch):
    stub(monkeypatch, {"summary": "Needs reports", "urgency": "high", "tasks": [
        {"dept": "billing", "action": "Attach MRI report", "doc_type": "investigation_report", "test_code": "MRI"},
        {"dept": "billing", "action": "Attach LFT", "doc_type": "investigation_report", "test_code": "LFT"}]})
    q = ai.interpret_query("send MRI and LFT", _case())
    assert q["source"] == "llm"
    assert q["tasks"][0]["doc_type"] is None and q["tasks"][0]["test_code"] is None   # MRI is not on the bill
    assert "not on this bill" in q["tasks"][0]["action"] and q["tasks"][0]["dept"] == "billing"
    assert q["tasks"][1]["doc_name"] == "LFT - Liver Function Test report"


def test_query_llm_terse_action_is_rewritten(monkeypatch):
    stub(monkeypatch, {"summary": "s", "urgency": "high", "tasks": [
        {"dept": "nursing", "action": "provide", "doc_type": "investigation_report", "test_code": "CXR"}]})
    q = ai.interpret_query("x-ray please", _case())
    assert q["tasks"][0]["action"] == "Attach the Chest X-ray report."


AUDIT = {"clean_invoice": {"claim_amount": 60000.0, "patient_payable": 450.0, "removed_amount": 1390.0,
                           "patient_lines": [{"code": "CON-GLV", "description": "Surgical gloves (pair)", "amount": 450.0}]}}


def test_explain_fallback_en_and_hi():
    en = ai.explain_bill(_case(), AUDIT, [], 1, "en")
    hi = ai.explain_bill(_case(), AUDIT, [], 1, "hi")
    assert en["source"] == hi["source"] == "rules"
    assert "450" in en["headline"] and "450" in hi["headline"]
    assert set(en["item_reasons"]) == {"CON-GLV"}


def test_explain_llm_wrong_number_is_rejected(monkeypatch):
    stub(monkeypatch, {"headline": "You pay Rs 4,500 today", "explanation": "x", "next_step": "y",
                       "item_reasons": [{"line_code": "CON-GLV", "reason": "not covered"}]})
    out = ai.explain_bill(_case(), AUDIT, [], 2, "en")
    assert out["source"] == "rules"  # 4,500 is not an amount on the bill


def test_explain_llm_correct_numbers_kept(monkeypatch):
    stub(monkeypatch, {"headline": "You pay Rs 450 today", "explanation": "Your insurer is asked for Rs 60,000.",
                       "next_step": "Wait for approval.", "item_reasons": [{"line_code": "CON-GLV", "reason": "not covered"}]})
    out = ai.explain_bill(_case(), AUDIT, [], 3, "en")
    assert out["source"] == "llm" and out["item_reasons"] == {"CON-GLV": "not covered"}
