"""Event bus: every workflow step is persisted to workflow_events and pushed
to live SSE subscribers. Safe to call from LangGraph worker threads."""
from __future__ import annotations

import asyncio
import threading
from typing import Any

from .db import SessionLocal, WorkflowEvent, iso


class EventBus:
    def __init__(self) -> None:
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue, str | None]] = []
        self._lock = threading.Lock()

    def subscribe(self, case_id: str | None = None) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        with self._lock:
            self._subs.append((asyncio.get_running_loop(), q, case_id))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs = [s for s in self._subs if s[1] is not q]

    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subs)
        for loop, q, case_filter in subs:
            if case_filter and event.get("case_id") not in (case_filter, None):
                continue
            try:
                loop.call_soon_threadsafe(q.put_nowait, event)
            except (RuntimeError, asyncio.QueueFull):
                pass  # loop closed or slow consumer: drop, the DB keeps the record


bus = EventBus()


def emit(case_id: str | None, type_: str, message: str, **data: Any) -> dict[str, Any]:
    with SessionLocal.begin() as s:
        ev = WorkflowEvent(case_id=case_id, type=type_, message=message, data=data)
        s.add(ev)
        s.flush()
        out = {"id": ev.id, "case_id": case_id, "type": type_, "message": message, "data": data, "at": iso(ev.at)}
    bus.publish(out)
    return out
