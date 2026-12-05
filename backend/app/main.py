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
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import llm, watchdog
from .agents import ai as ai_agent
from .agents.audit import rules
from .db import (Bed, DepartmentTask, DischargeCase, ErPatient, RagAuditLog, SessionLocal, WorkflowEvent,
                 init_db, iso, utcnow)
from .events import bus, emit
from .graph.workflow import DEPTS, WorkflowError, WorkflowService
from .rag.store import retriever
from .seed import seed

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
