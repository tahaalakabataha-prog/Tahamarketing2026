"""
AI Runtime — Structured logging.

In-process ring buffer of structured log entries. Every `AIRuntime.chat()`
invocation writes exactly one summary log entry (success or failure). The
entries are exposed through `/api/ai-runtime/logs` for operators.
"""
from __future__ import annotations

import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional


class AILogs:
    def __init__(self, *, max_entries: int = 1_000, enabled: bool = False):
        self._buffer: Deque[Dict[str, Any]] = deque(maxlen=max(1, int(max_entries)))
        self._enabled = bool(enabled)
        self._lock = threading.Lock()

    def set_enabled(self, value: bool) -> None:
        with self._lock:
            self._enabled = bool(value)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def record(
        self,
        *,
        request_id: str,
        provider: str,
        model: str,
        status: str,          # "success" | "error" | "cached"
        latency_ms: float,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        attempts: int,
        fallback_used: bool,
        cached: bool,
        error: Optional[str] = None,
        correlation_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        prompt_preview: Optional[str] = None,
    ) -> Dict[str, Any]:
        entry: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "provider": provider,
            "model": model,
            "status": status,
            "latency_ms": round(float(latency_ms), 2),
            "input_tokens": int(input_tokens),
            "output_tokens": int(output_tokens),
            "cost_usd": round(float(cost_usd), 6),
            "attempts": int(attempts),
            "fallback_used": bool(fallback_used),
            "cached": bool(cached),
            "error": error,
            "correlation_id": correlation_id,
            "conversation_id": conversation_id,
            "prompt_preview": None,  # Never retain user prompt content in runtime logs.
        }
        with self._lock:
            if self._enabled:
                self._buffer.append(entry)
        return entry

    def tail(self, *, limit: int = 100, provider: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            snapshot = list(self._buffer)
        # newest first
        snapshot.reverse()
        filtered = [
            entry for entry in snapshot
            if (provider is None or entry["provider"] == provider)
            and (status is None or entry["status"] == status)
        ]
        return filtered[: max(1, min(limit, len(filtered) or 1))]

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._buffer)
