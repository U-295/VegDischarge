"""End-to-end test of the 3-minute stage demo, run against the real API."""
import time  # test env (temp data dir, 1 s SLA, LLM off) is set in conftest.py

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.post("/api/demo/reset").raise_for_status()
        yield c


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def event_types(client, case_id):
    return [e["type"] for e in ok(client.get("/api/events", params={"case_id": case_id}))]


def test_full_demo_flow(client):
    cid = "C-1001"

    # Step 1: sign-off fans out to 3 departments in parallel
    case = ok(client.post(f"/api/cases/{cid}/sign-off"))
    assert case["status"] == "clearing"
    assert {t["dept"] for t in case["tasks"]} == {"nursing", "pharmacy", "billing"}
    assert case["pending"] == {"step": "department_confirmation", "waiting_for": ["nursing", "pharmacy", "billing"]}
    pharmacy = next(t for t in case["tasks"] if t["dept"] == "pharmacy")
    # 2x95 + 4x12 returned; tramadol is not returnable
    assert pharmacy["payload"]["total_credit"] == 238.0

    # cannot sign off twice; cannot confirm out of step
    assert client.post(f"/api/cases/{cid}/sign-off").status_code == 409
    assert client.post(f"/api/cases/{cid}/housekeeping/done").status_code == 409

    # escalation timer fires for unconfirmed tasks (SLA = 1 s in tests)
    deadline = time.time() + 6
    while "task.escalated" not in event_types(client, cid) and time.time() < deadline:
        time.sleep(0.2)
    assert "task.escalated" in event_types(client, cid)

    # Step 2: confirmations in any order; barrier holds until all 3
    ok(client.post(f"/api/cases/{cid}/departments/pharmacy/confirm", json={"by": "Pharmacist Joseph"}))
    assert client.post(f"/api/cases/{cid}/departments/pharmacy/confirm").status_code == 409
    case = ok(client.post(f"/api/cases/{cid}/departments/billing/confirm"))
    assert case["pending"]["waiting_for"] == ["nursing"]
    case = ok(client.post(f"/api/cases/{cid}/departments/nursing/confirm"))

    # Step 3: audit blocks on the missing LFT report and auto-corrects non-payables
    assert case["status"] == "audit_blocked"
    audit = case["audits"][-1]
    blocking = [f for f in audit["findings"] if f["severity"] == "block"]
    assert [f["missing_doc"] for f in blocking] == [{"type": "investigation_report", "test_code": "LFT"}]
    assert blocking[0]["citation"]["page"] == 128
    rule_ids = {f["rule_id"] for f in audit["findings"]}
    assert {"IRDAI-NPI-I", "IRDAI-NPI-II", "IRDAI-NPI-III"} <= rule_ids
    assert audit["summary"]["patient_payable"] == 450.0           # gloves 10 x 45
    assert audit["summary"]["removed_amount"] == 650 + 240 + 500  # admission kit + gauze + misc
    assert audit["duration_ms"] < 10_000
    # RAG checker: every citation verified against the PDFs; look-alike line flagged, not blocked
    assert audit["summary"]["citations_verified"] == audit["summary"]["citations"] > 0
    review = [f for f in audit["findings"] if f["severity"] == "review"]
    assert [f["line_code"] for f in review] == ["CON-ABB"]
    assert review[0]["suggestions"][0]["item"] == "ABDOMINAL BINDER"
    lft = blocking[0]["citation"]
    assert lft["verified"] and 128 in lft["verified_pages"] and lft["evidence"]
    assert case["pending"]["step"] == "audit_fix"
    # AI agent (rules fallback here) proposes a classification whose quote is verified on the PDF
    prop = review[0]["ai"]
    assert prop["verified"] and prop["applicable"] and prop["item"] == "ABDOMINAL BINDER"
    assert case["pending"]["ai_proposals"][0]["line_code"] == "CON-ABB"
    # an unverified / made-up reclassification is ignored by the workflow
    bogus = {"line_code": "PF-SURG", "list": "I", "n": 1}

    # fix: attach the LFT report + accept the AI proposal -> re-audit passes -> claim submitted
    case = ok(client.post(f"/api/cases/{cid}/audit/fix", json={
        "attachments": [{"type": "investigation_report", "name": "LFT report", "test_code": "LFT"}],
        "reclassify": [{"line_code": "CON-ABB", "list": prop["list"], "n": prop["n"]}, bogus]}))
    assert case["audits"][-1]["passed"] is True
    reclassed = [f for f in case["audits"][-1]["findings"] if f.get("reclassified")]
    assert [f["line_code"] for f in reclassed] == ["CON-ABB"]
    assert not any(f["severity"] == "review" for f in case["audits"][-1]["findings"])
    # patient-facing note: amounts come from the audit, fallback template in tests
    note = ok(client.get(f"/api/cases/{cid}/explain", params={"lang": "hi"}))
    assert note["lang"] == "hi" and note["totals"] == {k: case["audits"][-1]["summary"][k]
                                                       for k in ("claim_amount", "patient_payable", "removed_amount")}
    assert case["status"] == "awaiting_insurer"
    assert case["irdai_clock"]["seconds_left"] > 3 * 3600 - 60
    bundle = ok(client.get(f"/api/cases/{cid}/fhir"))
    claim = next(e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == "Claim")
    codes = {i["productOrService"]["coding"][0]["code"] for i in claim["item"]}
    assert "CON-GLV" not in codes and "CON-ADK" not in codes and "CON-ABB" not in codes and "PH-RET" in codes
    expected_total = round(sum(i["net"]["value"] for i in claim["item"]), 2)
    assert claim["total"]["value"] == expected_total

    # Step 4: insurer approves
    case = ok(client.post(f"/api/cases/{cid}/insurer/decision", json={"decision": "approved"}))
    assert case["status"] == "discharged"
    assert next(b for b in ok(client.get("/api/beds")) if b["id"] == "W3-12")["status"] == "cleaning"

    # Step 5: housekeeping -> bed locked for the highest-priority eligible ER patient
    case = ok(client.post(f"/api/cases/{cid}/housekeeping/done"))
    assert case["status"] == "completed" and case["pending"] is None
    bed = next(b for b in ok(client.get("/api/beds")) if b["id"] == "W3-12")
    assert bed["status"] == "locked" and bed["locked_for"] == "ER-202"   # ORANGE beats long-waiting YELLOW
    er = {p["id"]: p for p in ok(client.get("/api/er-queue"))}
    assert er["ER-202"]["status"] == "assigned"
    assert {"er_id": "ER-203", "reason": "needs icu bed"} in er["ER-202"]["assignment_reason"]["skipped"]

    types = event_types(client, cid)
    for t in ["discharge.signed_off", "task.created", "clearance.fanout_complete", "task.confirmed",
              "clearance.complete", "audit.completed", "audit.fix_applied", "claim.submitted",
              "bed.release_countdown", "claim.approved", "housekeeping.dispatched", "bed.sanitized", "bed.locked"]:
        assert t in types, t


def test_clean_case_passes_first_time_and_query_loop(client):
    cid = "C-1003"
    ok(client.post(f"/api/cases/{cid}/sign-off"))
    for d in ("nursing", "pharmacy", "billing"):
        case = ok(client.post(f"/api/cases/{cid}/departments/{d}/confirm"))
    assert case["status"] == "awaiting_insurer"
    assert case["audits"][-1]["summary"]["claim_amount"] > 100_000      # KYC required and present
    # insurer query sends it back to the fix gate, then resubmits
    case = ok(client.post(f"/api/cases/{cid}/insurer/decision", json={"decision": "query", "note": "Need X-ray film"}))
    assert case["pending"]["step"] == "audit_fix" and case["pending"]["reason"] == "insurer_query"
    tasks = case["pending"]["query"]["tasks"]                           # AI agent turned the note into tasks
    assert {"doc_type": "investigation_report", "test_code": "CXR"}.items() <= tasks[0].items()
    assert "ai.query_tasks" in event_types(client, cid)
    case = ok(client.post(f"/api/cases/{cid}/audit/fix", json={
        "attachments": [{"type": "investigation_report", "name": "Chest X-ray images", "test_code": "CXR"}]}))
    assert case["status"] == "awaiting_insurer"


def test_pmjay_case_flags_pending_hbp_rules(client):
    cid = "C-1002"
    ok(client.post(f"/api/cases/{cid}/sign-off"))
    for d in ("billing", "nursing", "pharmacy"):
        case = ok(client.post(f"/api/cases/{cid}/departments/{d}/confirm"))
    assert case["audits"][-1]["passed"] is True
    assert any(f["rule_id"] == "PMJAY-HBP-PENDING" for f in case["audits"][-1]["findings"])


def test_graph_endpoint(client):
    g = ok(client.get("/api/workflow/graph"))
    assert "clearance_barrier" in g["mermaid"] and "bed_lock" in g["mermaid"]


def test_rag_endpoints(client):
    res = ok(client.get("/api/rag/search", params={"q": "three hours discharge authorization", "k": 3}))
    assert res["results"][0]["doc_id"] == "MC_HEALTH_2024"
    assert ok(client.get("/api/rag/verify", params={"doc": "MC_HEALTH_2024", "quote": "within three hours"}))["verified"]
    assert ok(client.get("/api/rag/stats"))["chunks"] > 500
    st = ok(client.get("/api/ai/status"))
    assert st["provider"] == "groq" and st["enabled"] is False
