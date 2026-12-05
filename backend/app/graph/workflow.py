"""The 5-step discharge state machine (LangGraph).

  START
    -> sign_off                                   (step 1, T = 0)
    -> nursing_prep | pharmacy_prep | billing_prep  (step 2, parallel fan-out)
    -> dispatch_join                              (deferred join: all 3 tasks issued)
    -> clearance_barrier  <-loop until all 3 confirmed (1-tap human checkpoints)
    -> finalize_invoice                           (pharmacy credit merged into bill)
    -> audit  <-> audit_fix_gate                  (step 3, maker-checker; loops until no blockers)
    -> submit_claim                               (step 4, FHIR bundle + IRDAI 3 h clock)
    -> insurer_gate  (query -> audit_fix_gate)
    -> patient_exit -> housekeeping_gate -> bed_lock   (step 5, ER unblock)
  END

Human checkpoints use `interrupt()`, so a case can wait hours for a nurse or an
insurer and survive a server restart (SQLite checkpointer).
Code before an `interrupt()` call re-runs on every resume, so it only reads.
"""
from __future__ import annotations

import operator
import sqlite3
import threading
from datetime import timedelta
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import func, select

from ..agents import ai as ai_agent
from ..agents import audit as audit_agent
from ..agents import beds as bed_agent
from ..agents import clearance
from ..agents.fhir import build_claim_bundle
from ..config import CHECKPOINT_DB, ESCALATION_AFTER_SECONDS, HOUSEKEEPING_MINUTES, IRDAI_TAT_SECONDS, PATIENT_EXIT_MINUTES
from ..db import Bed, DepartmentTask, DischargeCase, ErPatient, RagAuditLog, SessionLocal, iso, utcnow
from ..events import emit

DEPTS = ("nursing", "pharmacy", "billing")
DEPT_LABEL = {"nursing": "Ward Nursing", "pharmacy": "Pharmacy", "billing": "Billing", "housekeeping": "Housekeeping"}


class DischargeState(TypedDict, total=False):
    case_id: str
    confirmed: Annotated[list[str], operator.add]
    audit_passed: bool
    insurer_approved: bool
    query: dict[str, Any] | None  # insurer query turned into tasks by the AI agent


def _minutes_since(t) -> float:
    return round((utcnow() - t).total_seconds() / 60, 1) if t else 0.0


def _latest_audit(s, case_id: str) -> RagAuditLog | None:
    return s.scalars(select(RagAuditLog).where(RagAuditLog.case_id == case_id)
                     .order_by(RagAuditLog.run_no.desc()).limit(1)).first()


# ── Step 1 ────────────────────────────────────────────────────────────────
def sign_off(state: DischargeState) -> dict:
    cid = state["case_id"]
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        c.status, c.signoff_at = "clearing", utcnow()
        doctor, name = c.attending_doctor, c.patient_name
    emit(cid, "discharge.signed_off", f"{doctor} signed off discharge for {name}. Clearance clock started (T = 0).")
    return {}


# ── Step 2: parallel fan-out ──────────────────────────────────────────────
def _make_prep(dept: str):
    build = {"nursing": clearance.nursing_checklist,
             "pharmacy": clearance.pharmacy_refund,
             "billing": clearance.billing_draft}[dept]

    def prep(state: DischargeState) -> dict:
        cid = state["case_id"]
        now = utcnow()
        with SessionLocal.begin() as s:
            payload = build(s.get(DischargeCase, cid))
            s.add(DepartmentTask(case_id=cid, dept=dept, payload=payload, created_at=now,
                                 due_at=now + timedelta(seconds=ESCALATION_AFTER_SECONDS)))
        summary = {"pharmacy": lambda p: f"refund draft Rs {p['total_credit']:,.2f}",
                   "billing": lambda p: f"invoice draft Rs {p['gross']:,.2f} ({p['line_count']} lines)",
                   "nursing": lambda p: f"{len(p['checklist'])}-item checklist"}[dept](payload)
        emit(cid, "task.created", f"{DEPT_LABEL[dept]} alerted: {summary}. 1-tap confirmation required.",
             dept=dept, payload=payload, sla_seconds=ESCALATION_AFTER_SECONDS)
        return {}

    prep.__name__ = f"{dept}_prep"
    return prep


def dispatch_join(state: DischargeState) -> dict:
    emit(state["case_id"], "clearance.fanout_complete",
         "All 3 departments alerted in parallel. Waiting at the barrier for their confirmations.")
    return {}


def clearance_barrier(state: DischargeState) -> dict:
    pending = [d for d in DEPTS if d not in state.get("confirmed", [])]
    value = interrupt({"step": "department_confirmation", "waiting_for": pending})
    dept, by = value["dept"], value.get("by") or DEPT_LABEL[value["dept"]]
    cid = state["case_id"]
    with SessionLocal.begin() as s:
        t = s.scalars(select(DepartmentTask).where(DepartmentTask.case_id == cid, DepartmentTask.dept == dept)).one()
        t.status, t.confirmed_at, t.confirmed_by = "confirmed", utcnow(), by
        took = _minutes_since(t.created_at)
    left = [d for d in pending if d != dept]
    emit(cid, "task.confirmed", f"{DEPT_LABEL[dept]} cleared by {by} in {took} min."
         + (f" Still waiting: {', '.join(DEPT_LABEL[d] for d in left)}." if left else ""),
         dept=dept, minutes=took, remaining=left)
    return {"confirmed": [dept]}


def route_barrier(state: DischargeState) -> str:
    return "finalize_invoice" if set(state.get("confirmed", [])) >= set(DEPTS) else "clearance_barrier"


def finalize_invoice(state: DischargeState) -> dict:
    cid = state["case_id"]
    with SessionLocal.begin() as s:
        tasks = {t.dept: t for t in s.scalars(select(DepartmentTask).where(DepartmentTask.case_id == cid))}
        c = s.get(DischargeCase, cid)
        c.final_invoice = clearance.finalize_invoice(tasks["billing"].payload, tasks["pharmacy"].payload)
        c.status, c.clearance_done_at = "auditing", utcnow()
        mins, inv = _minutes_since(c.signoff_at), c.final_invoice
    emit(cid, "clearance.complete",
         f"Barrier passed: all departments cleared {mins} min after sign-off. "
         f"Net bill Rs {inv['net']:,.2f} after Rs {inv['pharmacy_credit']:,.2f} pharmacy credit.",
         minutes_since_signoff=mins, invoice=inv)
    return {}


# ── Step 3: maker-checker audit ───────────────────────────────────────────
def audit(state: DischargeState) -> dict:
    cid = state["case_id"]
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        result = audit_agent.run_audit(c, c.final_invoice)
        run_no = (s.scalar(select(func.count()).where(RagAuditLog.case_id == cid)) or 0) + 1
        s.add(RagAuditLog(case_id=cid, run_no=run_no, passed=result["passed"], findings=result["findings"],
                          summary=result["summary"] | {"clean_invoice": result["clean_invoice"]},
                          duration_ms=result["duration_ms"]))
        c.status = "audit_passed" if result["passed"] else "audit_blocked"
        if result["passed"]:
            c.audit_passed_at = utcnow()
    sm = result["summary"]
    verdict = "PASSED" if result["passed"] else f"BLOCKED ({sm['blocking']} issue(s) must be fixed)"
    emit(cid, "audit.completed",
         f"Maker-checker audit #{run_no} {verdict} in {result['duration_ms']} ms. "
         f"{sm['warnings']} line(s) auto-corrected, {sm['reviews']} flagged for review; "
         f"{sm['citations_verified']}/{sm['citations']} citations verified against source PDFs. "
         f"Claim Rs {sm['claim_amount']:,.2f}, patient-payable Rs {sm['patient_payable']:,.2f}.",
         run_no=run_no, passed=result["passed"], findings=result["findings"], summary=sm)
    return {"audit_passed": result["passed"]}


def route_audit(state: DischargeState) -> str:
    return "submit_claim" if state.get("audit_passed") else "audit_fix_gate"


def audit_fix_gate(state: DischargeState) -> dict:
    cid = state["case_id"]
    with SessionLocal() as s:
        last = _latest_audit(s, cid)
        c = s.get(DischargeCase, cid)
        findings = last.findings if last else []
        blocking = [f for f in findings if f["severity"] == "block"]
        proposals = [{"line_code": f["line_code"], **f["ai"]} for f in findings if f.get("ai")]
        reason = "insurer_query" if c.status == "insurer_query" else "audit_blocked"
    value = interrupt({"step": "audit_fix", "reason": reason, "blocking": blocking, "ai_proposals": proposals,
                       "query": state.get("query") if reason == "insurer_query" else None})

    attach = value.get("attachments", [])
    remove = set(value.get("remove_line_codes", []))
    # only verified AI proposals from the latest audit can be applied, and only by a person
    applicable = {(p["line_code"], p["list"], p["n"]) for p in proposals if p.get("applicable")}
    reclass = [r for r in value.get("reclassify", []) if (r["line_code"], r["list"], r["n"]) in applicable]
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        c.attachments = [*c.attachments, *attach]
        if reclass:
            by = value.get("by", "Billing desk")
            rc = {r["line_code"]: {"list": r["list"], "n": r["n"], "by": by} for r in reclass}
            inv = dict(c.final_invoice)
            inv["lines"] = [l | {"reclass": rc[l["code"]]} if l["code"] in rc else l for l in inv["lines"]]
            c.final_invoice = inv
        if remove:
            c.invoice_lines = [l for l in c.invoice_lines if l["code"] not in remove]
            inv = dict(c.final_invoice)
            inv["lines"] = [l for l in inv["lines"] if l["code"] not in remove]
            inv["gross"] = round(sum(l["amount"] for l in inv["lines"] if l["amount"] > 0), 2)
            inv["net"] = round(inv["gross"] - inv["pharmacy_credit"], 2)
            c.final_invoice = inv
        c.status = "auditing"
    parts = ([f"attached {a['name']}" for a in attach] + [f"removed line {r}" for r in sorted(remove)]
             + [f"accepted AI suggestion for {r['line_code']} (List {r['list']} #{r['n']})" for r in reclass])
    emit(cid, "audit.fix_applied", f"{value.get('by', 'Billing desk')}: {'; '.join(parts) or 'no change'}. Re-running audit.",
         attachments=attach, removed=sorted(remove), reclassified=reclass)
    return {"audit_passed": False, "query": None}


# ── Step 4: NHCX submission + IRDAI clock ────────────────────────────────
def submit_claim(state: DischargeState) -> dict:
    cid = state["case_id"]
    now = utcnow()
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        clean = _latest_audit(s, cid).summary["clean_invoice"]
        c.fhir_bundle = build_claim_bundle(c, clean)
        c.submitted_at, c.status = now, "awaiting_insurer"
        c.irdai_deadline_at = now + timedelta(seconds=IRDAI_TAT_SECONDS)
        bed = s.get(Bed, c.bed_id)
        bed.release_eta = c.irdai_deadline_at + timedelta(minutes=PATIENT_EXIT_MINUTES + HOUSEKEEPING_MINUTES)
        bed.updated_at = now
        prep_min, deadline, eta, bed_id = _minutes_since(c.signoff_at), c.irdai_deadline_at, bed.release_eta, bed.id
        n_res = len(c.fhir_bundle["entry"])
    emit(cid, "claim.submitted",
         f"Clean FHIR R4 claim bundle ({n_res} resources) sent to NHCX/TPA, {prep_min} min after sign-off. "
         f"IRDAI 3-hour clock running (para 16a): decision due by {iso(deadline)}.",
         internal_prep_minutes=prep_min, irdai_deadline=iso(deadline), rule_id="IRDAI-TAT-002")
    emit(cid, "bed.release_countdown", f"ER notified: bed {bed_id} expected free by {iso(eta)} (worst case).",
         bed_id=bed_id, release_eta=iso(eta))
    return {}


def insurer_gate(state: DischargeState) -> dict:
    cid = state["case_id"]
    value = interrupt({"step": "insurer_decision"})
    approved = value.get("decision") == "approved"
    query = None
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        took = _minutes_since(c.submitted_at)
        if approved:
            c.approved_at, c.status = utcnow(), "approved"
        else:
            c.status = "insurer_query"
            query = ai_agent.interpret_query(value.get("note") or "", c)
    if approved:
        emit(cid, "claim.approved", f"Insurer granted final authorization in {took} min (IRDAI limit 180 min).",
             minutes=took, within_tat=took <= IRDAI_TAT_SECONDS / 60)
    else:
        emit(cid, "claim.query", f"Insurer raised a query after {took} min: {value.get('note', 'no details')}.",
             note=value.get("note"))
        who = "AI agent" if query["source"] == "llm" else "Keyword rules"
        emit(cid, "ai.query_tasks", f"{who} turned the query into {len(query['tasks'])} task(s): "
             + "; ".join(f"{t['dept']}: {t['action']}" for t in query["tasks"]), query=query)
    return {"insurer_approved": approved, "query": query}


def route_insurer(state: DischargeState) -> str:
    return "patient_exit" if state.get("insurer_approved") else "audit_fix_gate"


# ── Step 5: housekeeping + ER bed lock ───────────────────────────────────
def patient_exit(state: DischargeState) -> dict:
    cid = state["case_id"]
    now = utcnow()
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        c.discharged_at, c.status = now, "discharged"
        bed = s.get(Bed, c.bed_id)
        bed.status, bed.case_id, bed.updated_at = "cleaning", None, now
        bed.release_eta = now + timedelta(minutes=HOUSEKEEPING_MINUTES)
        s.add(DepartmentTask(case_id=cid, dept="housekeeping", created_at=now,
                             due_at=now + timedelta(minutes=HOUSEKEEPING_MINUTES),
                             payload={"bed_id": bed.id, "checklist": ["Terminal cleaning", "Linen change", "Disinfect surfaces", "Equipment check"]}))
        total, bed_id, eta = _minutes_since(c.signoff_at), bed.id, bed.release_eta
    emit(cid, "housekeeping.dispatched",
         f"Patient left at {total} min after sign-off. Housekeeping dispatched to {bed_id}; ready by {iso(eta)}.",
         bed_id=bed_id, total_minutes=total, release_eta=iso(eta))
    return {}


def housekeeping_gate(state: DischargeState) -> dict:
    cid = state["case_id"]
    value = interrupt({"step": "housekeeping"})
    with SessionLocal.begin() as s:
        t = s.scalars(select(DepartmentTask).where(DepartmentTask.case_id == cid,
                                                   DepartmentTask.dept == "housekeeping")).one()
        t.status, t.confirmed_at, t.confirmed_by = "confirmed", utcnow(), value.get("by", "Housekeeping")
        bed = s.get(Bed, t.payload["bed_id"])
        bed.status, bed.updated_at = "ready", utcnow()
        took, bed_id = _minutes_since(t.created_at), bed.id
    emit(cid, "bed.sanitized", f"Bed {bed_id} sanitized in {took} min.", bed_id=bed_id, minutes=took)
    return {}


def bed_lock(state: DischargeState) -> dict:
    cid = state["case_id"]
    now = utcnow()
    with SessionLocal.begin() as s:
        c = s.get(DischargeCase, cid)
        bed = s.get(Bed, c.bed_id)
        queue = list(s.scalars(select(ErPatient)))
        pick = bed_agent.pick_patient(bed, queue, now)
        c.status, c.bed_handed_over_at = "completed", now
        total = _minutes_since(c.signoff_at)
        w = pick["winner"]
        if w:
            p = s.get(ErPatient, w["er_id"])
            p.status, p.assigned_bed_id, p.assignment_reason = "assigned", bed.id, pick
            bed.status, bed.locked_for, bed.release_eta, bed.updated_at = "locked", p.id, None, now
    if w:
        emit(cid, "bed.locked",
             f"Bed {bed.id} locked for {w['name']} ({w['triage']}, waited {w['waited_min']} min, score {w['score']}). "
             f"Sign-off to ER handover: {total} min.",
             bed_id=bed.id, winner=w, ranking=pick["ranking"], skipped=pick["skipped"],
             formula=pick["formula"], total_minutes=total)
    else:
        emit(cid, "bed.ready", f"Bed {bed.id} ready; no matching ER patient waiting.", bed_id=bed.id)
    return {}


# ── Graph assembly ───────────────────────────────────────────────────────
def build_graph() -> StateGraph:
    g = StateGraph(DischargeState)
    g.add_node("sign_off", sign_off)
    for d in DEPTS:
        g.add_node(f"{d}_prep", _make_prep(d))
        g.add_edge("sign_off", f"{d}_prep")
        g.add_edge(f"{d}_prep", "dispatch_join")
    g.add_node("dispatch_join", dispatch_join, defer=True)
    g.add_node("clearance_barrier", clearance_barrier)
    g.add_node("finalize_invoice", finalize_invoice)
    g.add_node("audit", audit)
    g.add_node("audit_fix_gate", audit_fix_gate)
    g.add_node("submit_claim", submit_claim)
    g.add_node("insurer_gate", insurer_gate)
    g.add_node("patient_exit", patient_exit)
    g.add_node("housekeeping_gate", housekeeping_gate)
    g.add_node("bed_lock", bed_lock)

    g.add_edge(START, "sign_off")
    g.add_edge("dispatch_join", "clearance_barrier")
    g.add_conditional_edges("clearance_barrier", route_barrier, ["clearance_barrier", "finalize_invoice"])
    g.add_edge("finalize_invoice", "audit")
    g.add_conditional_edges("audit", route_audit, ["submit_claim", "audit_fix_gate"])
    g.add_edge("audit_fix_gate", "audit")
    g.add_edge("submit_claim", "insurer_gate")
    g.add_conditional_edges("insurer_gate", route_insurer, ["patient_exit", "audit_fix_gate"])
    g.add_edge("patient_exit", "housekeeping_gate")
    g.add_edge("housekeeping_gate", "bed_lock")
    g.add_edge("bed_lock", END)
    return g


class WorkflowError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


class WorkflowService:
    """Thread-safe wrapper: one LangGraph thread per discharge case."""

    def __init__(self, checkpoint_db: str = CHECKPOINT_DB):
        self._conn = sqlite3.connect(checkpoint_db, check_same_thread=False)
        self._saver = SqliteSaver(self._conn)
        self.graph = build_graph().compile(checkpointer=self._saver)
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @staticmethod
    def _cfg(case_id: str) -> dict:
        return {"configurable": {"thread_id": case_id}}

    def _lock(self, case_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(case_id, threading.Lock())

    def started(self, case_id: str) -> bool:
        return bool(self.graph.get_state(self._cfg(case_id)).values)

    def pending(self, case_id: str) -> dict[str, Any] | None:
        st = self.graph.get_state(self._cfg(case_id))
        for task in st.tasks:
            for intr in task.interrupts:
                return intr.value
        return None

    def start(self, case_id: str) -> dict | None:
        with self._lock(case_id):
            if self.started(case_id):
                raise WorkflowError(f"Discharge for {case_id} already started")
            self.graph.invoke({"case_id": case_id, "confirmed": []}, self._cfg(case_id))
            return self.pending(case_id)

    def resume(self, case_id: str, step: str, value: dict[str, Any]) -> dict | None:
        with self._lock(case_id):
            p = self.pending(case_id)
            if not p or p["step"] != step:
                raise WorkflowError(f"Case {case_id} is not waiting for '{step}' (waiting for: {p and p['step']})")
            if step == "department_confirmation" and value["dept"] not in p["waiting_for"]:
                raise WorkflowError(f"{value['dept']} is not pending for {case_id}")
            self.graph.invoke(Command(resume=value), self._cfg(case_id))
            return self.pending(case_id)

    def reset(self, case_ids: list[str]) -> None:
        for cid in case_ids:
            self._saver.delete_thread(cid)
