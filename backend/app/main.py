"""VegDischarge-AI API.

Run:  uvicorn app.main:app --reload   (from backend/)
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import llm, watchdog
from .agents import ai as ai_agent
from .agents.audit import document_checklist, preflight, rules
from .config import PROJECT_DIR
from .db import (Bed, DepartmentTask, DischargeCase, ErPatient, RagAuditLog, SessionLocal, WorkflowEvent,
                 init_db, iso, utcnow)
from .events import bus, emit
from .graph.workflow import DEPTS, WorkflowError, WorkflowService
from .rag.store import page_view, retriever
from .seed import TEMPLATES, from_template, seed

workflow: WorkflowService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global workflow
    init_db()
    with SessionLocal() as s:
        if not s.get(DischargeCase, "C-1001"):
            seed(reset=False)
    workflow = WorkflowService()
    retriever()  # warm the BM25 index so the first audit stays fast
    task = asyncio.create_task(watchdog.run_forever())
    yield
    task.cancel()


app = FastAPI(title="VegDischarge-AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(WorkflowError)
async def workflow_error(_: Request, exc: WorkflowError):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


# ── serializers ──────────────────────────────────────────────────────────
def task_out(t: DepartmentTask) -> dict:
    now = utcnow()
    return {"id": t.id, "dept": t.dept, "status": t.status, "payload": t.payload,
            "created_at": iso(t.created_at), "due_at": iso(t.due_at),
            "seconds_left": None if t.status != "pending" else round((t.due_at - now).total_seconds()),
            "escalation_level": t.escalation_level, "confirmed_at": iso(t.confirmed_at), "confirmed_by": t.confirmed_by}


def case_out(c: DischargeCase, s, full: bool = False) -> dict:
    now = utcnow()
    out = {
        "id": c.id, "patient_name": c.patient_name, "uhid": c.uhid, "age": c.age, "sex": c.sex,
        "ward": c.ward, "bed_id": c.bed_id, "payer_type": c.payer_type, "payer_name": c.payer_name,
        "diagnosis": c.diagnosis, "icd10": c.icd10, "procedure": c.procedure,
        "attending_doctor": c.attending_doctor, "status": c.status,
        "timeline": {k: iso(getattr(c, k)) for k in ("admitted_at", "signoff_at", "clearance_done_at", "audit_passed_at",
                                                   "submitted_at", "approved_at", "discharged_at", "bed_handed_over_at")},
        "irdai_clock": None if not c.irdai_deadline_at else {
            "deadline": iso(c.irdai_deadline_at), "breached": c.irdai_breached,
            "seconds_left": None if c.approved_at else round((c.irdai_deadline_at - now).total_seconds())},
        "minutes_since_signoff": round((now - c.signoff_at).total_seconds() / 60, 1) if c.signoff_at else None,
        "pending": workflow.pending(c.id) if workflow else None,
    }
    if full:
        tasks = s.scalars(select(DepartmentTask).where(DepartmentTask.case_id == c.id).order_by(DepartmentTask.id))
        audits = s.scalars(select(RagAuditLog).where(RagAuditLog.case_id == c.id).order_by(RagAuditLog.run_no))
        out |= {
            "medications": c.medications, "invoice_lines": c.invoice_lines, "attachments": c.attachments,
            "final_invoice": c.final_invoice, "fhir_bundle": c.fhir_bundle,
            "tasks": [task_out(t) for t in tasks],
            "audits": [{"run_no": a.run_no, "passed": a.passed, "findings": a.findings, "summary": a.summary,
                        "duration_ms": a.duration_ms, "at": iso(a.created_at)} for a in audits],
        }
    return out


def bed_out(b: Bed) -> dict:
    return {"id": b.id, "ward": b.ward, "bed_type": b.bed_type, "status": b.status, "case_id": b.case_id,
            "locked_for": b.locked_for, "release_eta": iso(b.release_eta), "updated_at": iso(b.updated_at)}


def er_out(p: ErPatient) -> dict:
    return {"id": p.id, "name": p.name, "complaint": p.complaint, "triage": p.triage,
            "needs_bed_type": p.needs_bed_type, "arrived_at": iso(p.arrived_at),
            "waited_min": round((utcnow() - p.arrived_at).total_seconds() / 60, 1),
            "status": p.status, "assigned_bed_id": p.assigned_bed_id, "assignment_reason": p.assignment_reason}


def _case_or_404(s, case_id: str) -> DischargeCase:
    c = s.get(DischargeCase, case_id)
    if not c:
        raise HTTPException(404, f"Unknown case {case_id}")
    return c


def _detail(case_id: str) -> dict:
    with SessionLocal() as s:
        return case_out(_case_or_404(s, case_id), s, full=True)


# ── request bodies ───────────────────────────────────────────────────────
class ConfirmBody(BaseModel):
    by: str | None = Field(None, description="Name/role of the confirming staff member")


class Attachment(BaseModel):
    type: str
    name: str
    test_code: str | None = None


class Reclassify(BaseModel):
    line_code: str
    list: Literal["I", "II", "III", "IV"]
    n: int


class AuditFixBody(BaseModel):
    attachments: list[Attachment] = []
    remove_line_codes: list[str] = []
    reclassify: list[Reclassify] = Field([], description="Accept verified AI look-alike proposals")
    by: str | None = None


class InsurerBody(BaseModel):
    decision: Literal["approved", "query"]
    note: str | None = None


CATEGORIES = ("room", "professional", "procedure", "pharmacy", "investigation", "consumable", "implant", "misc")


class BillLine(BaseModel):
    description: str = Field(..., min_length=2, max_length=80)
    category: Literal[CATEGORIES]  # type: ignore[valid-type]
    qty: float = Field(1, gt=0, le=1000)
    unit_price: float = Field(..., ge=0, le=10_000_000)
    test_code: str | None = Field(None, pattern=r"^[A-Z0-9_]{2,20}$",
                                  description="Required for investigations: the report is matched on it")


class DocBody(BaseModel):
    type: Literal[tuple(ai_agent.DOC_TYPES)]  # type: ignore[valid-type]
    name: str | None = Field(None, max_length=80)
    test_code: str | None = Field(None, pattern=r"^[A-Z0-9_]{2,20}$")


class NewCase(BaseModel):
    template: Literal["surgical", "medical", "pmjay"]
    patient_name: str = Field(..., min_length=2, max_length=60)
    age: int = Field(..., ge=0, le=120)
    sex: Literal["M", "F", "O"]
    diagnosis: str | None = Field(None, max_length=120)
    icd10: str | None = Field(None, max_length=10)
    procedure: str | None = Field(None, max_length=120)
    payer_name: str | None = Field(None, max_length=80)
    attending_doctor: str | None = Field(None, max_length=60)


# ── routes ───────────────────────────────────────────────────────────────
@app.get("/api/health")
def health():
    return {"ok": True, "rules_version": rules()["version"]}


@app.post("/api/demo/reset", summary="Reset all demo data and workflow threads")
def demo_reset():
    with SessionLocal() as s:
        ids = list(s.scalars(select(DischargeCase.id)))
    seed(reset=True)
    with SessionLocal() as s:
        ids = sorted(set(ids) | set(s.scalars(select(DischargeCase.id))))
    workflow.reset(ids)
    emit(None, "demo.reset", "Demo data reset.")
    return {"ok": True}


@app.get("/api/cases")
def list_cases():
    with SessionLocal() as s:
        return [case_out(c, s) for c in s.scalars(select(DischargeCase).order_by(DischargeCase.id))]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return _detail(case_id)


@app.post("/api/cases/{case_id}/sign-off", summary="Step 1: doctor sign-off starts the workflow")
def sign_off(case_id: str):
    with SessionLocal() as s:
        _case_or_404(s, case_id)
    workflow.start(case_id)
    return _detail(case_id)


@app.post("/api/cases/{case_id}/departments/{dept}/confirm", summary="Step 2: 1-tap department confirmation")
def confirm_department(case_id: str, dept: Literal["nursing", "pharmacy", "billing"], body: ConfirmBody | None = None):
    workflow.resume(case_id, "department_confirmation", {"dept": dept, "by": body.by if body else None})
    return _detail(case_id)


@app.post("/api/cases/{case_id}/audit/fix", summary="Step 3: fix blocking audit findings, then re-audit")
def audit_fix(case_id: str, body: AuditFixBody):
    if not body.attachments and not body.remove_line_codes and not body.reclassify:
        raise HTTPException(422, "Provide at least one attachment, line to remove or AI proposal to accept")
    workflow.resume(case_id, "audit_fix", {"attachments": [a.model_dump(exclude_none=True) for a in body.attachments],
                                           "remove_line_codes": body.remove_line_codes,
                                           "reclassify": [r.model_dump() for r in body.reclassify],
                                           "by": body.by or "Billing desk"})
    return _detail(case_id)


@app.post("/api/cases/{case_id}/insurer/decision", summary="Step 4: simulated insurer/TPA response")
def insurer_decision(case_id: str, body: InsurerBody):
    workflow.resume(case_id, "insurer_decision", body.model_dump())
    return _detail(case_id)


@app.post("/api/cases/{case_id}/housekeeping/done", summary="Step 5: housekeeping marks the bed sanitized")
def housekeeping_done(case_id: str, body: ConfirmBody | None = None):
    workflow.resume(case_id, "housekeeping", {"by": (body.by if body else None) or "Housekeeping"})
    return _detail(case_id)


@app.get("/api/cases/{case_id}/explain", summary="AI: plain-language bill note for the patient (en / hi)")
def explain(case_id: str, lang: Literal["en", "hi"] = "en"):
    with SessionLocal() as s:
        c = _case_or_404(s, case_id)
        last = s.scalars(select(RagAuditLog).where(RagAuditLog.case_id == case_id)
                         .order_by(RagAuditLog.run_no.desc()).limit(1)).first()
        if not last:
            raise HTTPException(409, "No audit yet: the bill is explained after the maker-checker audit")
        return ai_agent.explain_bill(c, last.summary, last.findings, last.run_no, lang)


@app.get("/api/ai/status", summary="Is the LLM layer on? (Groq; deterministic fallback otherwise)")
def ai_status():
    return llm.status()


# ── Live input: new cases, bill and documents before sign-off ────────────
def _editable_or_409(c: DischargeCase) -> None:
    if c.status != "admitted" or (workflow and workflow.started(c.id)):
        raise HTTPException(409, "The bill and documents lock at sign-off; fix them in the audit step instead")


@app.post("/api/cases", status_code=201, summary="Create a synthetic case from a template (surgical / medical / PM-JAY)")
def create_case(body: NewCase):
    if body.diagnosis and not body.icd10:
        raise HTTPException(422, "A new diagnosis needs its ICD-10 code (the claim is coded on it)")
    now = utcnow()
    with SessionLocal.begin() as s:
        ids = [i for i in s.scalars(select(DischargeCase.id)) if i.startswith("C-2")]
        n = max([int(i[2:]) for i in ids if i[2:].isdigit()] + [2000]) + 1
        case_id = f"C-{n}"
        beds = {b for b in s.scalars(select(Bed.id)) if b.startswith("W4-")}
        k = 1
        while f"W4-{k:02d}" in beds:
            k += 1
        bed_id = f"W4-{k:02d}"
        fields = body.model_dump(exclude={"template"})
        s.add(from_template(body.template, case_id, bed_id, now, **fields))
        s.add(Bed(id=bed_id, ward="Ward 4", bed_type="general", status="occupied", case_id=case_id))
    emit(case_id, "case.created", f"{body.patient_name} admitted to {bed_id} from the {body.template} template "
                                  f"(synthetic demo case).", template=body.template, bed_id=bed_id)
    return _detail(case_id)


@app.get("/api/case-templates")
def case_templates():
    return {k: {"from": v[0], "ward": v[1]} for k, v in TEMPLATES.items()}


@app.post("/api/cases/{case_id}/bill/lines", status_code=201, summary="Add a bill line (before sign-off)")
def add_bill_line(case_id: str, body: BillLine):
    if body.category == "investigation" and not body.test_code:
        raise HTTPException(422, "An investigation line needs a test code, so its report can be matched")
    with SessionLocal.begin() as s:
        c = _case_or_404(s, case_id)
        _editable_or_409(c)
        used = {l["code"] for l in c.invoice_lines}
        n = 1
        while f"USR-{n:03d}" in used:
            n += 1
        line = {"code": f"USR-{n:03d}", "description": body.description.strip(), "category": body.category,
                "qty": body.qty, "unit_price": body.unit_price, "amount": round(body.qty * body.unit_price, 2),
                "added_by": "user"}
        if body.test_code:
            line["test_code"] = body.test_code
        c.invoice_lines = [*c.invoice_lines, line]
    emit(case_id, "bill.line_added", f"Bill line added: {line['description']} (Rs {line['amount']:,.0f}).",
         line_code=line["code"])
    return _detail(case_id)


@app.delete("/api/cases/{case_id}/bill/lines/{code}", summary="Remove a bill line (before sign-off)")
def remove_bill_line(case_id: str, code: str):
    with SessionLocal.begin() as s:
        c = _case_or_404(s, case_id)
        _editable_or_409(c)
        line = next((l for l in c.invoice_lines if l["code"] == code), None)
        if not line:
            raise HTTPException(404, f"No bill line {code}")
        c.invoice_lines = [l for l in c.invoice_lines if l["code"] != code]
    emit(case_id, "bill.line_removed", f"Bill line removed: {line['description']}.", line_code=code)
    return _detail(case_id)


@app.post("/api/cases/{case_id}/documents", status_code=201, summary="Attach a document (before sign-off)")
def add_document(case_id: str, body: DocBody):
    if body.type == "investigation_report" and not body.test_code:
        raise HTTPException(422, "An investigation report needs the test code it reports on")
    with SessionLocal.begin() as s:
        c = _case_or_404(s, case_id)
        _editable_or_409(c)
        doc = {"type": body.type, "name": body.name or ai_agent.DOC_TYPES[body.type], "added_by": "user"}
        if body.test_code:
            doc["test_code"] = body.test_code
        c.attachments = [*c.attachments, doc]
    emit(case_id, "document.added", f"Document attached: {doc['name']}.", doc_type=body.type)
    return _detail(case_id)


@app.delete("/api/cases/{case_id}/documents/{index}", summary="Detach a document (before sign-off)")
def remove_document(case_id: str, index: int):
    with SessionLocal.begin() as s:
        c = _case_or_404(s, case_id)
        _editable_or_409(c)
        if not 0 <= index < len(c.attachments):
            raise HTTPException(404, f"No document #{index}")
        doc = c.attachments[index]
        c.attachments = [a for i, a in enumerate(c.attachments) if i != index]
    emit(case_id, "document.removed", f"Document detached: {doc['name']}.", doc_type=doc["type"])
    return _detail(case_id)


@app.get("/api/cases/{case_id}/file", summary="Case file: itemised bill with live rule flags + document checklist")
def case_file(case_id: str):
    with SessionLocal() as s:
        c = _case_or_404(s, case_id)
        lines = c.final_invoice["lines"] if c.final_invoice else c.invoice_lines
        flags = preflight(c, lines)
        checklist = document_checklist(c, lines)
        out_lines = [{**l, "flags": flags.get(l["code"], [])} for l in lines]
        return {
            "case_id": c.id, "editable": c.status == "admitted" and not (workflow and workflow.started(c.id)),
            "bill_source": "final invoice (after pharmacy returns)" if c.final_invoice else "draft bill",
            "patient": {"name": c.patient_name, "uhid": c.uhid, "age": c.age, "sex": c.sex, "ward": c.ward,
                        "bed_id": c.bed_id, "payer_name": c.payer_name, "payer_type": c.payer_type,
                        "policy_no": c.policy_no, "preauth_id": c.preauth_id, "diagnosis": c.diagnosis,
                        "icd10": c.icd10, "procedure": c.procedure, "is_surgical": c.is_surgical,
                        "attending_doctor": c.attending_doctor, "admitted_at": iso(c.admitted_at),
                        "signoff_at": iso(c.signoff_at)},
            "medications": c.medications, "nursing_items": c.nursing_items,
            "lines": out_lines,
            "gross": round(sum(l["amount"] for l in lines), 2),
            "flagged_amount": round(sum(l["amount"] for l in out_lines if l["flags"]), 2),
            "checklist": checklist,
            "missing": [d for d in checklist if d["required"] and not d["present"]],
            "attachments": [{**a, "index": i} for i, a in enumerate(c.attachments)],
            "synthetic": True,
        }


@app.get("/api/cases/{case_id}/fhir", summary="Download the FHIR claim bundle")
def get_fhir(case_id: str):
    with SessionLocal() as s:
        c = _case_or_404(s, case_id)
        if not c.fhir_bundle:
            raise HTTPException(404, "Claim not generated yet")
        return c.fhir_bundle


@app.get("/api/beds")
def list_beds():
    with SessionLocal() as s:
        return [bed_out(b) for b in s.scalars(select(Bed).order_by(Bed.id))]


@app.get("/api/er-queue")
def er_queue():
    with SessionLocal() as s:
        return [er_out(p) for p in s.scalars(select(ErPatient).order_by(ErPatient.arrived_at))]


@app.get("/api/events")
def list_events(case_id: str | None = None, after_id: int = 0, limit: int = Query(200, le=1000)):
    with SessionLocal() as s:
        q = select(WorkflowEvent).where(WorkflowEvent.id > after_id)
        if case_id:
            q = q.where(WorkflowEvent.case_id == case_id)
        return [{"id": e.id, "case_id": e.case_id, "type": e.type, "message": e.message, "data": e.data, "at": iso(e.at)}
                for e in s.scalars(q.order_by(WorkflowEvent.id).limit(limit))]


@app.get("/api/events/stream", summary="Server-Sent Events: live workflow feed")
async def event_stream(request: Request, case_id: str | None = None):
    q = bus.subscribe(case_id)

    async def gen():
        try:
            yield "retry: 2000\n\n"
            while not await request.is_disconnected():
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"id: {ev['id']}\nevent: {ev['type']}\ndata: {json.dumps(ev)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            bus.unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/workflow/graph", summary="Mermaid diagram of the LangGraph state machine")
def workflow_graph():
    return {"mermaid": workflow.graph.get_graph().draw_mermaid(), "departments": list(DEPTS)}


# ── RAG: "Ask the rulebook" + citation verification ──────────────────────
@app.get("/api/rag/search", summary="Search the indexed IRDAI corpus (BM25, deterministic)")
def rag_search(q: str = Query(..., min_length=2), k: int = Query(5, ge=1, le=20), doc: str | None = None,
               include_rules: bool = True):
    kinds = ("text", "rule") if include_rules else ("text",)
    hits = retriever().search(q, k=k, doc_ids=[doc] if doc else None, kinds=kinds)
    return {"query": q, "results": [h.out() for h in hits]}


@app.get("/api/rag/verify", summary="Check that a quote occurs verbatim in a source document")
def rag_verify(doc: str, quote: str = Query(..., min_length=4)):
    return retriever().verify_quote(doc, quote)


@app.get("/api/rag/stats")
def rag_stats():
    r = retriever()
    srcs = rules()["sources"]
    by_doc: dict = {}
    for c in r.chunks:
        by_doc.setdefault(c["doc_id"], {"title": srcs[c["doc_id"]]["title"], "chunks": 0})["chunks"] += 1
    return {"chunks": len(r.chunks), "documents": by_doc, "retriever": "BM25 (k1=1.5, b=0.75)"}


# ── Source viewer: the real IRDAI page behind every citation ─────────────
def _source_or_404(doc: str) -> dict:
    src = rules()["sources"].get(doc)
    if not src:
        raise HTTPException(404, f"Unknown source {doc}")
    return src


@app.get("/api/rag/page", summary="Original page text of an IRDAI source with the quote highlighted")
def rag_page(doc: str, page: int = Query(..., ge=1), quote: str | None = Query(None, max_length=2000)):
    src = _source_or_404(doc)
    v = page_view(doc, page, quote)
    if v is None:
        raise HTTPException(404, f"{doc} has no indexed page {page}")
    f = src.get("file")
    pdf = f"/api/docs/{doc}.pdf" if f and (PROJECT_DIR / f).is_file() else None
    check = retriever().verify_quote(doc, quote) if quote and len(quote) >= 4 else None
    return v | {"title": src["title"], "ref": src.get("ref"), "date": str(src.get("date") or ""),
                "url": src.get("url"), "pdf_url": pdf, "quote": quote,
                "verified": bool(check and check["verified"]), "found_on": check["pages"] if check else []}


@app.get("/api/docs/{doc}.pdf", summary="The original IRDAI PDF (open at #page=N)")
def source_pdf(doc: str):
    f = _source_or_404(doc).get("file")
    path = (PROJECT_DIR / f).resolve() if f else None
    if not path or not path.is_file() or (PROJECT_DIR / "docs").resolve() not in path.parents:
        raise HTTPException(404, f"No PDF on file for {doc}")
    return FileResponse(path, media_type="application/pdf", headers={"Content-Disposition": "inline"})
