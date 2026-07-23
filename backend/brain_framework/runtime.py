"""
Brain Framework — Brain Runtime.

The Runtime wraps a single brain execution with:
  · lifecycle transitions (READY → BUSY → READY / ERRORED)
  · metrics recording
  · bus events (`brain.request`, `brain.response`)
  · request/response logging
  · idempotent structured error handling (never raises)

Every code path that runs a brain — Executive selects, Scheduler
dequeues, Collaboration fan-outs — flows through `BrainRuntime.run()`.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from executive import BrainRequest, BrainResponse

from .base import BaseBrain
from .contracts import BrainState, MessageKind


class BrainRuntime:
    def __init__(
        self, *,
        lifecycle,             # BrainLifecycleManager
        metrics,               # BrainMetrics
        bus,                   # CommunicationBus
        logger,                # BrainLogger
    ) -> None:
        self._lifecycle = lifecycle
        self._metrics = metrics
        self._bus = bus
        self._logger = logger

    def run(
        self,
        brain: BaseBrain,
        *,
        action: str,
        inputs: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
        step_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> BrainResponse:
        request = BrainRequest(
            request_id=uuid4().hex,
            action=action,
            inputs=dict(inputs or {}),
            context=dict(context or {}),
            step_id=step_id,
            correlation_id=correlation_id,
        )
        # publish start
        self._bus.publish(
            topic="brain.request",
            payload={"brain_id": brain.id, "action": action, "request_id": request.request_id},
            sender=brain.id, kind=MessageKind.REQUEST,
            correlation_id=correlation_id,
        )
        self._logger.log(brain_id=brain.id, level="info",
                         message=f"→ {action}", details={"request_id": request.request_id})

        # transition READY→BUSY when applicable
        current = self._lifecycle.state_of(brain.id)
        if current == BrainState.PAUSED:
            response = BrainResponse(
                brain_id=brain.id, step_id=step_id, status="failed",
                output={}, confidence=0.0,
                errors=["brain paused"], reasoning=["brain in PAUSED state"],
            )
            self._metrics.record(brain.id, status="failed", confidence=0.0,
                                 latency_ms=0.0, error="paused")
            return response
        if current == BrainState.READY:
            try:
                self._lifecycle.transition(brain.id, BrainState.BUSY, note=f"executing {action}")
            except Exception:  # noqa: BLE001
                pass

        # dispatch
        started = time.perf_counter()
        try:
            response = brain.execute(request)
        except Exception as error:  # noqa: BLE001
            latency = round((time.perf_counter() - started) * 1000.0, 2)
            self._metrics.record(brain.id, status="failed", confidence=0.0,
                                 latency_ms=latency, error=str(error))
            self._lifecycle.record_failure(brain.id, error=str(error))
            self._logger.log(brain_id=brain.id, level="error",
                             message=f"crash: {error}", details={"latency_ms": latency})
            self._bus.publish(
                topic="brain.response",
                payload={"brain_id": brain.id, "status": "failed", "error": str(error),
                         "latency_ms": latency},
                sender=brain.id, kind=MessageKind.RESPONSE, correlation_id=correlation_id,
            )
            # restore state
            if self._lifecycle.state_of(brain.id) == BrainState.BUSY:
                try:
                    self._lifecycle.transition(brain.id, BrainState.READY, note="after crash")
                except Exception:  # noqa: BLE001
                    pass
            return BrainResponse(
                brain_id=brain.id, step_id=step_id, status="failed",
                output={}, confidence=0.0, errors=[str(error)],
                reasoning=[f"{type(error).__name__}: {error}"],
            )

        latency = round((time.perf_counter() - started) * 1000.0, 2)
        self._metrics.record(
            brain.id, status=response.status,
            confidence=float(response.confidence or 0.0),
            latency_ms=latency, error="; ".join(response.errors) if response.errors else None,
        )
        if response.status == "completed" and not response.errors:
            self._lifecycle.record_success(brain.id)
        else:
            self._lifecycle.record_failure(brain.id, error="; ".join(response.errors) or response.status)

        # publish end
        self._bus.publish(
            topic="brain.response",
            payload={"brain_id": brain.id, "status": response.status,
                     "confidence": response.confidence, "latency_ms": latency},
            sender=brain.id, kind=MessageKind.RESPONSE, correlation_id=correlation_id,
        )
        self._logger.log(brain_id=brain.id, level="info",
                         message=f"← {response.status}",
                         details={"latency_ms": latency, "confidence": response.confidence})

        # restore state to READY
        if self._lifecycle.state_of(brain.id) == BrainState.BUSY:
            try:
                self._lifecycle.transition(brain.id, BrainState.READY, note="after execution")
            except Exception:  # noqa: BLE001
                pass
        return response


# ─── shared logger — small, self-contained ────────────────────────────────
class BrainLogger:
    """Framework-scoped structured log ring buffer."""

    def __init__(self, *, max_entries: Optional[int] = None) -> None:
        from collections import deque
        from .config import get_settings
        cap = max_entries if max_entries is not None else get_settings().logs_max_entries
        self._buffer = deque(maxlen=max(1, int(cap)))
        import threading as _t
        self._lock = _t.Lock()

    def log(self, *, brain_id: str, level: str, message: str,
            details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "brain_id": brain_id, "level": level, "message": message,
            "details": details or {},
        }
        with self._lock:
            self._buffer.append(entry)
        return entry

    def tail(self, *, limit: int = 100, brain_id: Optional[str] = None,
             level: Optional[str] = None) -> list:
        with self._lock:
            items = list(self._buffer)
        items.reverse()
        filtered = [e for e in items
                    if (brain_id is None or e["brain_id"] == brain_id)
                    and (level is None or e["level"] == level)]
        return filtered[: max(1, min(limit, len(filtered) or 1))]

    def size(self) -> int:
        with self._lock:
            return len(self._buffer)

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()
