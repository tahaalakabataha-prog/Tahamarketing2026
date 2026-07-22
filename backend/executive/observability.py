"""
Executive Intelligence — Observability.

Four small classes provide the operator surface:

  · ExecutiveLogger      — ring-buffer of structured log entries.
  · ExecutiveTimeline    — per-run ordered timeline of phase transitions.
  · ExecutiveEvents      — a global event bus + ring buffer.
  · ExecutiveDiagnostics — the read-only aggregator that powers
                           `/api/executive/diagnostics`.
"""
from __future__ import annotations

import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable, Deque, Dict, List, Optional

from .brain_interfaces import BrainRegistry
from .config import get_settings
from .contracts import (
    ExecutiveEvent,
    ExecutiveResult,
    ExecutiveStatus,
    TimelineEvent,
)
from .memory import ExecutiveMemory, SessionManager


# ─── Logger ────────────────────────────────────────────────────────────────
class ExecutiveLogger:
    def __init__(self, *, max_entries: Optional[int] = None) -> None:
        cap = max_entries if max_entries is not None else get_settings().logs_max_entries
        self._buffer: Deque[Dict[str, Any]] = deque(maxlen=max(1, int(cap)))
        self._lock = threading.Lock()

    def log(
        self,
        *,
        request_id: str,
        phase: ExecutiveStatus,
        message: str,
        level: str = "info",
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "phase": phase.value if isinstance(phase, ExecutiveStatus) else str(phase),
            "level": level,
            "message": message,
            "details": details or {},
        }
        with self._lock:
            self._buffer.append(entry)
        return entry

    def tail(
        self,
        *,
        limit: int = 100,
        request_id: Optional[str] = None,
        level: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            snapshot = list(self._buffer)
        snapshot.reverse()
        filtered = [
            entry for entry in snapshot
            if (request_id is None or entry["request_id"] == request_id)
            and (level is None or entry["level"] == level)
        ]
        return filtered[: max(1, min(limit, len(filtered) or 1))]

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._buffer)


# ─── Timeline ──────────────────────────────────────────────────────────────
class ExecutiveTimeline:
    """Per-run ordered timeline. `events` list on the ExecutiveResult is
    populated by this class."""

    def __init__(self) -> None:
        self._events: List[TimelineEvent] = []
        self._lock = threading.Lock()

    def append(self, phase: ExecutiveStatus, message: str, details: Optional[Dict[str, Any]] = None) -> TimelineEvent:
        event = TimelineEvent(phase=phase, message=message, details=details or {})
        with self._lock:
            self._events.append(event)
        return event

    def snapshot(self) -> List[TimelineEvent]:
        with self._lock:
            return list(self._events)

    def duration_seconds(self) -> float:
        with self._lock:
            if not self._events:
                return 0.0
            first = self._events[0].timestamp
            last = self._events[-1].timestamp
        return (last - first).total_seconds()


# ─── Events (global bus + buffer) ─────────────────────────────────────────
Subscriber = Callable[[ExecutiveEvent], None]


class ExecutiveEvents:
    def __init__(self, *, max_entries: Optional[int] = None) -> None:
        cap = max_entries if max_entries is not None else get_settings().events_max_entries
        self._buffer: Deque[ExecutiveEvent] = deque(maxlen=max(1, int(cap)))
        self._subscribers: List[Subscriber] = []
        self._lock = threading.Lock()

    def publish(self, kind: str, payload: Optional[Dict[str, Any]] = None) -> ExecutiveEvent:
        event = ExecutiveEvent(kind=kind, payload=payload or {})
        with self._lock:
            self._buffer.append(event)
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber(event)
            except Exception:  # noqa: BLE001 — never let a subscriber break publishing
                pass
        return event

    def subscribe(self, subscriber: Subscriber) -> None:
        with self._lock:
            if subscriber not in self._subscribers:
                self._subscribers.append(subscriber)

    def unsubscribe(self, subscriber: Subscriber) -> None:
        with self._lock:
            if subscriber in self._subscribers:
                self._subscribers.remove(subscriber)

    def tail(self, *, limit: int = 100, kind: Optional[str] = None) -> List[ExecutiveEvent]:
        with self._lock:
            snapshot = list(self._buffer)
        snapshot.reverse()
        if kind is not None:
            snapshot = [event for event in snapshot if event.kind == kind]
        return snapshot[: max(1, min(limit, len(snapshot) or 1))]

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._buffer)


# ─── Diagnostics ──────────────────────────────────────────────────────────
class ExecutiveDiagnostics:
    def __init__(
        self,
        *,
        registry: BrainRegistry,
        logger: ExecutiveLogger,
        events: ExecutiveEvents,
        session_manager: SessionManager,
        memory: ExecutiveMemory,
    ) -> None:
        self._registry = registry
        self._logger = logger
        self._events = events
        self._sessions = session_manager
        self._memory = memory

    def snapshot(self) -> Dict[str, Any]:
        settings = get_settings()
        return {
            "settings": {
                "quality_threshold": settings.quality_threshold,
                "auto_approve_threshold": settings.auto_approve_threshold,
                "reject_below_threshold": settings.reject_below_threshold,
                "max_retry_attempts": settings.max_retry_attempts,
                "max_plan_steps": settings.max_plan_steps,
                "default_strategy": settings.default_strategy,
                "require_human_approval_for_high_risk": settings.require_human_approval_for_high_risk,
                "session_ttl_seconds": settings.session_ttl_seconds,
            },
            "brains": [meta.model_dump() for meta in self._registry.list_metadata()],
            "brain_count": self._registry.size(),
            "logs_size": self._logger.size(),
            "events_size": self._events.size(),
            "sessions": [
                {"session_id": sid, **self._sessions.get_or_create(sid).snapshot()}
                for sid in self._sessions.list_ids()
            ],
            "memory_persistent": self._memory.persistent,
        }
