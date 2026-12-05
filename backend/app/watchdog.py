"""Background timers: department escalations and the IRDAI 3-hour breach alarm.

Level 1 at the SLA (default 15 min), level 2 at 2x SLA. Deterministic: driven
only by stored timestamps, so restarting the server does not lose or repeat alerts.
"""
from __future__ import annotations

import asyncio

from sqlalchemy import select

from .config import ESCALATION_AFTER_SECONDS, WATCHDOG_INTERVAL_SECONDS
from .db import DepartmentTask, DischargeCase, SessionLocal, utcnow
from .events import emit

ESCALATE_TO = {
    "nursing": ["Ward Charge Nurse", "Nursing Superintendent"],
    "pharmacy": ["Pharmacy In-charge", "Chief Pharmacist"],
    "billing": ["Billing Supervisor", "Revenue Cycle Manager"],
    "housekeeping": ["Housekeeping Supervisor", "Facility Manager"],
}


def check_once() -> list[dict]:
    now = utcnow()
    out = []
    with SessionLocal.begin() as s:
        for t in s.scalars(select(DepartmentTask).where(DepartmentTask.status == "pending")):
            overdue = (now - t.due_at).total_seconds()
            level = 0 if overdue < 0 else (1 if overdue < max(ESCALATION_AFTER_SECONDS, 1) else 2)
            if level > t.escalation_level:
                t.escalation_level, t.escalated_at = level, now
                out.append((t.case_id, "task.escalated",
                            f"{t.dept.title()} confirmation overdue: escalated to {ESCALATE_TO[t.dept][level - 1]} (level {level}).",
                            {"dept": t.dept, "level": level, "escalated_to": ESCALATE_TO[t.dept][level - 1]}))
        for c in s.scalars(select(DischargeCase).where(DischargeCase.status == "awaiting_insurer",
                                                       DischargeCase.irdai_breached.is_(False))):
            if c.irdai_deadline_at and now > c.irdai_deadline_at:
                c.irdai_breached = True
                out.append((c.id, "irdai.tat_breached",
                            "IRDAI 3-hour limit breached: additional hospital charges are borne by the insurer (para 16b).",
                            {"rule_id": "IRDAI-TAT-003"}))
    return [emit(cid, typ, msg, **data) for cid, typ, msg, data in out]


async def run_forever() -> None:
    while True:
        try:
            await asyncio.to_thread(check_once)
        except Exception as exc:  # keep the timer alive; surface the problem in the feed
            emit(None, "watchdog.error", f"Watchdog error: {exc}")
        await asyncio.sleep(WATCHDOG_INTERVAL_SECONDS)
