"""Source viewer, case file and live input: what a judge can click, inspect and type during the demo."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.post("/api/demo/reset").raise_for_status()
        yield c


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


# ── 1. Source viewer ─────────────────────────────────────────────────────
def test_source_page_highlights_the_cited_quote(client):
    v = ok(client.get("/api/rag/page", params={"doc": "MC_STD_2020", "page": 27, "quote": "ABDOMINAL BINDER"}))
    assert v["found"] and v["title"].startswith("Master Circular on Standardization")
    a, b = v["highlights"][0]
    assert v["text"][a:b].upper() == "ABDOMINAL BINDER"
    assert v["pdf_url"] == "/api/docs/MC_STD_2020.pdf"


def test_source_page_says_when_a_quote_is_not_on_the_page(client):
    v = ok(client.get("/api/rag/page", params={"doc": "MC_STD_2020", "page": 27, "quote": "belts are always payable"}))
    assert not v["found"] and v["highlights"] == [] and not v["verified"]
    # asked for the wrong page: the viewer says where the quote really is
    v = ok(client.get("/api/rag/page", params={"doc": "MC_STD_2020", "page": 26, "quote": "ABDOMINAL BINDER"}))
    assert not v["found"] and v["verified"] and v["found_on"] == [27]


def test_every_audit_citation_opens_with_a_highlight(client):
    file = ok(client.get("/api/cases/C-1001/file"))
    cites = [d["citation"] for d in file["checklist"]] + [f["citation"] for l in file["lines"] for f in l["flags"]]
    assert cites
    for c in cites:
        pages = [c["page"]] if c["page"] else []
        hits = [ok(client.get("/api/rag/page", params={"doc": c["doc_id"], "page": p, "quote": c["quote"]}))["found"]
                for p in pages]
        assert all(hits), c


def test_pdf_is_served_inline_and_unknown_sources_404(client):
    r = client.get("/api/docs/MC_STD_2020.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"
    assert client.get("/api/docs/NOPE.pdf").status_code == 404
    assert client.get("/api/docs/MC_TPA_2020.pdf").status_code == 404   # listed, but no file on disk
    assert client.get("/api/rag/page", params={"doc": "MC_STD_2020", "page": 9999}).status_code == 404


# ── 2. Case file ─────────────────────────────────────────────────────────
def test_case_file_flags_the_bill_lines_the_audit_will_catch(client):
    f = ok(client.get("/api/cases/C-1001/file"))
    flags = {l["code"]: {x["kind"] for x in l["flags"]} for l in f["lines"]}
    assert flags["LAB-LFT"] == {"missing_report"}
    assert "patient" in flags["CON-GLV"]            # gloves: IRDAI List I
    assert "review" in flags["CON-ABB"]             # abdominal belt: look-alike, human review
    assert flags["RM-GEN"] == set()
    missing = [d["name"] for d in f["missing"]]
    assert missing == ["LFT - Liver Function Test report"]
    ot = next(d for d in f["checklist"] if d["id"] == "DOC-OT-NOTES")
    assert ot["required"] and ot["present"]
    assert f["editable"] and f["synthetic"]


# ── 3. Live input ────────────────────────────────────────────────────────
def test_bill_editor_adds_and_removes_lines_and_flags_update(client):
    cid = "C-1002"
    case = ok(client.post(f"/api/cases/{cid}/bill/lines",
                          json={"description": "Surgical gloves (pair)", "category": "consumable", "qty": 4, "unit_price": 45}), 201)
    line = case["invoice_lines"][-1]
    assert line["code"] == "USR-001" and line["amount"] == 180
    f = ok(client.get(f"/api/cases/{cid}/file"))
    assert {x["kind"] for x in next(l for l in f["lines"] if l["code"] == "USR-001")["flags"]} == {"patient"}

    # an investigation needs a test code; with one, its missing report is flagged at once
    assert client.post(f"/api/cases/{cid}/bill/lines",
                       json={"description": "Serum ferritin", "category": "investigation", "unit_price": 700}).status_code == 422
    ok(client.post(f"/api/cases/{cid}/bill/lines",
                   json={"description": "Serum ferritin", "category": "investigation", "unit_price": 700, "test_code": "FERRITIN"}), 201)
    f = ok(client.get(f"/api/cases/{cid}/file"))
    assert any(d["test_code"] == "FERRITIN" for d in f["missing"])

    # attaching the report clears it
    ok(client.post(f"/api/cases/{cid}/documents",
                   json={"type": "investigation_report", "name": "Ferritin report", "test_code": "FERRITIN"}), 201)
    assert not ok(client.get(f"/api/cases/{cid}/file"))["missing"]

    ok(client.delete(f"/api/cases/{cid}/bill/lines/USR-001"))
    assert client.delete(f"/api/cases/{cid}/bill/lines/USR-001").status_code == 404
    assert client.post(f"/api/cases/{cid}/documents", json={"type": "passport"}).status_code == 422


def test_new_case_from_template_runs_through_the_real_audit(client):
    case = ok(client.post("/api/cases", json={"template": "surgical", "patient_name": "Test Patient", "age": 41, "sex": "F",
                                              "diagnosis": "Acute appendicitis", "icd10": "K35.80",
                                              "procedure": "Laparoscopic appendectomy"}), 201)
    cid = case["id"]
    assert cid == "C-2001" and case["bed_id"] == "W4-01" and case["status"] == "admitted"
    assert case["diagnosis"] == "Acute appendicitis"
    assert any(b["id"] == "W4-01" and b["case_id"] == cid for b in ok(client.get("/api/beds")))

    # the judge removes the OT notes before sign-off -> the audit must block on it
    file = ok(client.get(f"/api/cases/{cid}/file"))
    ot = next(a for a in file["attachments"] if a["type"] == "ot_notes")
    ok(client.delete(f"/api/cases/{cid}/documents/{ot['index']}"))
    assert "DOC-OT-NOTES" in {d["id"] for d in ok(client.get(f"/api/cases/{cid}/file"))["missing"]}

    ok(client.post(f"/api/cases/{cid}/sign-off"))
    # the bill locks at sign-off
    assert client.post(f"/api/cases/{cid}/bill/lines",
                       json={"description": "x ray", "category": "misc", "unit_price": 1}).status_code == 409
    assert client.delete(f"/api/cases/{cid}/documents/0").status_code == 409
    for dept in ("nursing", "pharmacy", "billing"):
        case = ok(client.post(f"/api/cases/{cid}/departments/{dept}/confirm", json={"by": "test"}))
    audit = case["audits"][-1]
    assert not audit["passed"]
    blocks = {f["rule_id"] for f in audit["findings"] if f["severity"] == "block"}
    assert "DOC-OT-NOTES" in blocks and "AUDIT-DOC-INV-001" in blocks   # OT notes + the template's LFT

    assert ok(client.post("/api/cases", json={"template": "pmjay", "patient_name": "Second", "age": 9, "sex": "M"}), 201)["id"] == "C-2002"
    assert client.post("/api/cases", json={"template": "medical", "patient_name": "X", "age": 1, "sex": "M",
                                           "diagnosis": "Typhoid"}).status_code == 422   # new diagnosis needs its ICD-10
    assert client.post("/api/cases", json={"template": "dental", "patient_name": "X", "age": 1, "sex": "M"}).status_code == 422


def test_demo_reset_clears_custom_cases(client):
    ok(client.post("/api/demo/reset"))
    ids = {c["id"] for c in ok(client.get("/api/cases"))}
    assert ids == {"C-1001", "C-1002", "C-1003"}
    assert not any(b["id"].startswith("W4-") for b in ok(client.get("/api/beds")))
