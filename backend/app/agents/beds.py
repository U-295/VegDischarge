"""Agent 3: deterministic ER bed allocation.

score = triage weight + 0.25 x minutes waited (capped at 240 min)
Only patients whose required bed type matches the freed bed are eligible.
Ties break on earlier arrival, then id, so the same queue always gives the same answer.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

TRIAGE_WEIGHT = {"RED": 100, "ORANGE": 70, "YELLOW": 40, "GREEN": 10}
WAIT_POINTS_PER_MIN = 0.25
WAIT_CAP_MIN = 240


def score(patient, now: datetime) -> dict[str, Any]:
    waited = max(0.0, (now - patient.arrived_at).total_seconds() / 60)
    triage_pts = TRIAGE_WEIGHT[patient.triage]
    wait_pts = round(min(waited, WAIT_CAP_MIN) * WAIT_POINTS_PER_MIN, 2)
    return {"er_id": patient.id, "name": patient.name, "triage": patient.triage,
            "waited_min": round(waited, 1), "triage_points": triage_pts, "wait_points": wait_pts,
            "score": round(triage_pts + wait_pts, 2)}


def pick_patient(bed, queue: list, now: datetime) -> dict[str, Any]:
    waiting = [p for p in queue if p.status == "waiting"]
    eligible = [p for p in waiting if p.needs_bed_type == bed.bed_type]
    skipped = [{"er_id": p.id, "reason": f"needs {p.needs_bed_type} bed"} for p in waiting if p not in eligible]
    ranked = sorted((score(p, now) | {"_arr": p.arrived_at} for p in eligible),
                    key=lambda s: (-s["score"], s["_arr"], s["er_id"]))
    for s in ranked:
        s.pop("_arr")
    return {"winner": ranked[0] if ranked else None, "ranking": ranked, "skipped": skipped,
            "formula": f"triage weight {TRIAGE_WEIGHT} + {WAIT_POINTS_PER_MIN} x minutes waited (cap {WAIT_CAP_MIN})"}
