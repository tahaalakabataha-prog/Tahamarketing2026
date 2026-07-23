"""
Brain Framework — Metrics + Monitoring + Diagnostics.

`BrainMetrics`      — per-brain rolling counters.
`BrainMonitoring`   — aggregates metrics into readable snapshots + alerts.
`BrainDiagnostics`  — the single struct returned by `/api/brains/diagnostics`.
"""
from __future__ import annotations

import threading
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

from .config import get_settings
from .contracts import BrainState, BrainStats


class BrainMetrics:
    def __init__(self, *, window_seconds: Optional[int] = None) -> None:
        self._stats: Dict[str, BrainStats] = {}
        self._events: Deque[Tuple[float, str, bool, float, float]] = deque()
        self._window_seconds = window_seconds if window_seconds is not None else get_settings().metrics_window_seconds
        self._lock = threading.Lock()

    def _ensure(self, brain_id: str) -> BrainStats:
        stats = self._stats.get(brain_id)
        if stats is None:
            stats = BrainStats(brain_id=brain_id)
            self._stats[brain_id] = stats
        return stats

    def record(
        self, brain_id: str, *, status: str, confidence: float, latency_ms: float,
        error: Optional[str] = None,
    ) -> BrainStats:
        import time as _t
        with self._lock:
            stats = self._ensure(brain_id)
            stats.calls_total += 1
            stats.last_latency_ms = float(latency_ms)
            stats.last_confidence = float(confidence)
            stats.last_status = status
            stats.last_error = error
            stats.last_executed_at = datetime.now(timezone.utc)
            stats.total_latency_ms += float(latency_ms)
            stats.total_confidence += float(confidence)
            if status == "completed":
                stats.calls_success += 1
            elif status == "needs_review":
                stats.calls_needs_review += 1
                stats.calls_success += 1     # counted as non-failure
            else:
                stats.calls_failed += 1
            self._events.append((
                _t.time(), brain_id, status == "completed", float(latency_ms), float(confidence),
            ))
            self._prune_locked()
            return stats

    def stats_of(self, brain_id: str) -> Optional[BrainStats]:
        with self._lock:
            return self._stats.get(brain_id)

    def all_stats(self) -> Dict[str, BrainStats]:
        with self._lock:
            return dict(self._stats)

    def window_summary(self) -> Dict[str, Dict[str, Any]]:
        import time as _t
        with self._lock:
            self._prune_locked()
            samples: Dict[str, List[Tuple[bool, float, float]]] = defaultdict(list)
            for _ts, bid, ok, latency, confidence in self._events:
                samples[bid].append((ok, latency, confidence))
        summary: Dict[str, Dict[str, Any]] = {}
        for bid, rows in samples.items():
            total = len(rows)
            successes = sum(1 for ok, _l, _c in rows if ok)
            latencies = sorted([latency for _ok, latency, _c in rows])
            confidences = [c for _ok, _l, c in rows]
            summary[bid] = {
                "calls": total,
                "success_rate": round(successes / total, 4) if total else 0.0,
                "avg_latency_ms": round(sum(latencies) / total, 2) if total else 0.0,
                "p95_latency_ms": round(latencies[max(0, int(total * 0.95) - 1)], 2) if total else 0.0,
                "avg_confidence": round(sum(confidences) / total, 4) if total else 0.0,
            }
        return summary

    def reset(self) -> None:
        with self._lock:
            self._stats.clear()
            self._events.clear()

    def _prune_locked(self) -> None:
        import time as _t
        cutoff = _t.time() - self._window_seconds
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()


# ─── Monitoring ──────────────────────────────────────────────────────────
class BrainMonitoring:
    def __init__(self, metrics: BrainMetrics, lifecycle) -> None:
        self._metrics = metrics
        self._lifecycle = lifecycle

    def snapshot(self) -> Dict[str, Any]:
        settings = get_settings()
        window = self._metrics.window_summary()
        alerts: List[Dict[str, Any]] = []
        for bid, row in window.items():
            if row["calls"] >= 3 and (1 - row["success_rate"]) >= settings.monitoring_alert_error_rate:
                alerts.append({
                    "brain_id": bid, "level": "warning",
                    "reason": "error_rate_above_threshold",
                    "error_rate": round(1 - row["success_rate"], 4),
                    "threshold": settings.monitoring_alert_error_rate,
                })
        return {
            "window": window,
            "alerts": alerts,
            "lifecycle": self._lifecycle.snapshot(),
        }


# ─── Diagnostics ─────────────────────────────────────────────────────────
class BrainDiagnostics:
    def __init__(
        self, *, registry, lifecycle, metrics: BrainMetrics,
        monitoring: BrainMonitoring, queue, bus, tools, prompts, shared_memory,
    ) -> None:
        self._registry = registry
        self._lifecycle = lifecycle
        self._metrics = metrics
        self._monitoring = monitoring
        self._queue = queue
        self._bus = bus
        self._tools = tools
        self._prompts = prompts
        self._shared_memory = shared_memory

    def snapshot(self) -> Dict[str, Any]:
        specs = self._registry.list_specs()
        settings = get_settings()
        return {
            "settings": {
                "brains_root": settings.brains_root,
                "auto_discover_on_boot": settings.auto_discover_on_boot,
                "queue_max_size": settings.queue_max_size,
                "max_concurrent_executions": settings.max_concurrent_executions,
                "default_collaboration_strategy": settings.default_collaboration_strategy,
                "conflict_confidence_gap": settings.conflict_confidence_gap,
                "monitoring_alert_error_rate": settings.monitoring_alert_error_rate,
            },
            "brains": [
                {
                    "id": spec.id,
                    "version": spec.version,
                    "priority": spec.priority.value,
                    "tags": spec.tags,
                    "folder": spec.folder,
                    "state": self._lifecycle.state_of(spec.id).value,
                    "health": self._lifecycle.health_of(spec.id).value,
                    "capabilities": [cap.id for cap in spec.metadata.capabilities],
                    "supported_actions": spec.metadata.supported_actions,
                    "stats": (self._metrics.stats_of(spec.id).model_dump()
                              if self._metrics.stats_of(spec.id) else None),
                }
                for spec in specs
            ],
            "brain_count": self._registry.size(),
            "queue_pending": self._queue.size(),
            "bus_buffered": self._bus.size(),
            "tools": self._tools.snapshot(),
            "shared_memory_persistent": self._shared_memory.persistent,
            "monitoring": self._monitoring.snapshot(),
        }
