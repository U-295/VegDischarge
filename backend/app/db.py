"""SQLAlchemy models for the core tables.

SQLite by default so the demo runs anywhere; point VEG_DATABASE_URL at
PostgreSQL (with pgvector for the RAG module) for a real deployment.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def utcnow() -> datetime:
    """Naive UTC timestamp (SQLite has no tz support)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


class Base(DeclarativeBase):
    pass


class DischargeCase(Base):
    __tablename__ = "discharge_cases"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    patient_name: Mapped[str] = mapped_column(String)
    uhid: Mapped[str] = mapped_column(String)
    age: Mapped[int] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(1))
    ward: Mapped[str] = mapped_column(String)
    bed_id: Mapped[str] = mapped_column(String)
    payer_type: Mapped[str] = mapped_column(String)          # "insurer" | "pmjay"
    payer_name: Mapped[str] = mapped_column(String)
    policy_no: Mapped[str] = mapped_column(String)
    preauth_id: Mapped[str] = mapped_column(String)
    diagnosis: Mapped[str] = mapped_column(String)
    icd10: Mapped[str] = mapped_column(String)
    procedure: Mapped[str | None] = mapped_column(String, nullable=True)
    is_surgical: Mapped[bool] = mapped_column(Boolean, default=False)
    is_medico_legal: Mapped[bool] = mapped_column(Boolean, default=False)
    attending_doctor: Mapped[str] = mapped_column(String)
    admitted_at: Mapped[datetime] = mapped_column(DateTime)

    # clinical / billing inputs (from the HIS in production; seeded for the demo)
    medications: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    invoice_lines: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    nursing_items: Mapped[list[str]] = mapped_column(JSON, default=list)

    # workflow outputs
    status: Mapped[str] = mapped_column(String, default="admitted")
    final_invoice: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    fhir_bundle: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    signoff_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    clearance_done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    audit_passed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    irdai_deadline_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    irdai_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    bed_handed_over_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DepartmentTask(Base):
    __tablename__ = "department_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("discharge_cases.id"))
    dept: Mapped[str] = mapped_column(String)                 # nursing | pharmacy | billing | housekeeping
    status: Mapped[str] = mapped_column(String, default="pending")  # pending | confirmed
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String, nullable=True)


class RagAuditLog(Base):
    __tablename__ = "rag_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("discharge_cases.id"))
    run_no: Mapped[int] = mapped_column(Integer)
    passed: Mapped[bool] = mapped_column(Boolean)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Bed(Base):
    __tablename__ = "bed_inventory"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    ward: Mapped[str] = mapped_column(String)
    bed_type: Mapped[str] = mapped_column(String)             # general | icu | isolation
    status: Mapped[str] = mapped_column(String)               # occupied | cleaning | ready | locked
    case_id: Mapped[str | None] = mapped_column(String, nullable=True)
    locked_for: Mapped[str | None] = mapped_column(String, nullable=True)
    release_eta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ErPatient(Base):
    __tablename__ = "er_queue"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    complaint: Mapped[str] = mapped_column(String)
    triage: Mapped[str] = mapped_column(String)               # RED | ORANGE | YELLOW | GREEN
    needs_bed_type: Mapped[str] = mapped_column(String)
    arrived_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String, default="waiting")  # waiting | assigned
    assigned_bed_id: Mapped[str | None] = mapped_column(String, nullable=True)
    assignment_reason: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class WorkflowEvent(Base):
    """Append-only audit trail; also the source of the live SSE feed."""
    __tablename__ = "workflow_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    type: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


def init_db(drop: bool = False) -> None:
    if drop:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
