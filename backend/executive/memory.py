"""
Executive Intelligence — Memory, State, Session.

Three tightly-related but conceptually distinct stores:

  · ExecutiveMemory   — long-lived key/value learnings across sessions.
                        Backed by AI Runtime's MemoryContext when available.
  · ExecutiveState    — per-run state (status, current phase, live step).
  · ExecutiveSession  — a bounded ring buffer of past executive runs
                        + the session-level metadata (user_id, tags).
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import get_settings
from .contracts import ExecutiveResult, ExecutiveStatus


# ─── Memory ────────────────────────────────────────────────────────────────
class ExecutiveMemory:
    """Thin wrapper over `ai_runtime.MemoryContext` (falls back to in-mem)."""

    def __init__(self) -> None:
        self._local: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._backing = None
        try:
            from ai_runtime import MemoryContext  # optional
            self._backing = MemoryContext()
        except Exception:  # noqa: BLE001
            self._backing = None

    @property
    def persistent(self) -> bool:
        return self._backing is not None and getattr(self._backing, "persistent", False)

    def _scope(self, scope: str) -> str:
        prefix = get_settings().memory_scope_prefix
        return f"{prefix}{scope}"

    def put(self, scope: str, key: str, value: Any, *, tags: Optional[List[str]] = None) -> None:
        full_scope = self._scope(scope)
        if self._backing is not None:
            try:
                self._backing.put(full_scope, key, value, tags=list(tags or []))
                return
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._local.setdefault(full_scope, {})[key] = {
                "value": value, "tags": list(tags or []),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def get(self, scope: str, key: str) -> Optional[Any]:
        full_scope = self._scope(scope)
        if self._backing is not None:
            try:
                item = self._backing.get(full_scope, key)
                if item is not None:
                    return item.value
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            entry = self._local.get(full_scope, {}).get(key)
        return entry["value"] if entry else None

    def search(self, scope: str, *, tag: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        full_scope = self._scope(scope)
        if self._backing is not None:
            try:
                items = self._backing.search(full_scope, tag=tag, limit=limit)
                return [{"key": item.key, "value": item.value, "tags": item.tags} for item in items]
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            entries = self._local.get(full_scope, {})
        result = [
            {"key": key, "value": v["value"], "tags": v["tags"]}
            for key, v in entries.items()
            if tag is None or tag in v.get("tags", [])
        ]
        return result[: max(1, limit)]

    def clear(self) -> None:
        with self._lock:
            self._local.clear()


# ─── State (single run) ───────────────────────────────────────────────────
class ExecutiveState:
    """Per-run mutable state — updated as the run progresses."""

    def __init__(self, request_id: str) -> None:
        self.request_id = request_id
        self.status: ExecutiveStatus = ExecutiveStatus.RECEIVED
        self.current_step: int = 0
        self.attempts: int = 1
        self.started_at: datetime = datetime.now(timezone.utc)
        self.updated_at: datetime = self.started_at
        self.notes: List[str] = []
        self._lock = threading.Lock()

    def transition(self, status: ExecutiveStatus, *, note: Optional[str] = None) -> None:
        with self._lock:
            self.status = status
            self.updated_at = datetime.now(timezone.utc)
            if note:
                self.notes.append(f"{status.value}: {note}")

    def bump_step(self) -> int:
        with self._lock:
            self.current_step += 1
            return self.current_step

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "request_id": self.request_id,
                "status": self.status.value,
                "current_step": self.current_step,
                "attempts": self.attempts,
                "started_at": self.started_at.isoformat(),
                "updated_at": self.updated_at.isoformat(),
                "notes": list(self.notes),
            }


# ─── Session (across runs) ────────────────────────────────────────────────
class ExecutiveSession:
    """Session-level bookkeeping: recent runs + a session-scoped context bag."""

    def __init__(self, session_id: str, *, max_runs: int = 50) -> None:
        self.session_id = session_id
        self._runs: "OrderedDict[str, ExecutiveResult]" = OrderedDict()
        self._max_runs = max(1, int(max_runs))
        self._context: Dict[str, Any] = {}
        self.created_at = datetime.now(timezone.utc)
        self.last_activity_at = self.created_at
        self._lock = threading.Lock()

    def record(self, result: ExecutiveResult) -> None:
        with self._lock:
            self._runs[result.run_id] = result
            self._runs.move_to_end(result.run_id)
            while len(self._runs) > self._max_runs:
                self._runs.popitem(last=False)
            self.last_activity_at = datetime.now(timezone.utc)

    def recent(self, limit: int = 20) -> List[ExecutiveResult]:
        with self._lock:
            items = list(self._runs.values())
        return list(reversed(items))[: max(1, limit)]

    def get(self, run_id: str) -> Optional[ExecutiveResult]:
        with self._lock:
            return self._runs.get(run_id)

    def set_context(self, key: str, value: Any) -> None:
        with self._lock:
            self._context[key] = value

    def get_context(self, key: str) -> Optional[Any]:
        with self._lock:
            return self._context.get(key)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "session_id": self.session_id,
                "created_at": self.created_at.isoformat(),
                "last_activity_at": self.last_activity_at.isoformat(),
                "runs_count": len(self._runs),
                "context_keys": list(self._context.keys()),
            }


class SessionManager:
    """Process-wide session store."""

    def __init__(self, *, max_sessions: int = 128) -> None:
        self._sessions: "OrderedDict[str, ExecutiveSession]" = OrderedDict()
        self._max_sessions = max(1, int(max_sessions))
        self._lock = threading.Lock()

    def get_or_create(self, session_id: Optional[str]) -> ExecutiveSession:
        sid = session_id or "default"
        with self._lock:
            if sid not in self._sessions:
                self._sessions[sid] = ExecutiveSession(sid)
                while len(self._sessions) > self._max_sessions:
                    self._sessions.popitem(last=False)
            self._sessions.move_to_end(sid)
            return self._sessions[sid]

    def list_ids(self) -> List[str]:
        with self._lock:
            return list(self._sessions.keys())

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()
