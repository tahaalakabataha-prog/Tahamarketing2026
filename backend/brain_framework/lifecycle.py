"""
Brain Framework — Lifecycle Manager + Capability Engine.

`BrainLifecycleManager` owns the state machine for every brain in the
registry: REGISTERED → LOADING → READY → BUSY/PAUSED/ERRORED → UNLOADED.
Every transition emits an event to the CommunicationBus.

`CapabilityEngine` answers "which brains can do X?" — with scoring so
selection is not just "the first one that says yes". Score factors:
priority tier, current health, average confidence, error rate, and
average latency.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from .base import BaseBrain
from .config import get_settings
from .contracts import BrainHealth, BrainPriorityTier, BrainState


# ─── LifecycleManager ─────────────────────────────────────────────────────
class BrainLifecycleError(Exception):
    pass


class BrainLifecycleManager:
    _ALLOWED = {
        BrainState.REGISTERED: {BrainState.LOADING, BrainState.UNLOADED},
        BrainState.LOADING: {BrainState.READY, BrainState.ERRORED, BrainState.UNLOADED},
        BrainState.READY: {BrainState.BUSY, BrainState.PAUSED, BrainState.ERRORED, BrainState.UNLOADED, BrainState.LOADING},
        BrainState.BUSY: {BrainState.READY, BrainState.ERRORED, BrainState.PAUSED, BrainState.UNLOADED},
        BrainState.PAUSED: {BrainState.READY, BrainState.UNLOADED, BrainState.ERRORED},
        BrainState.ERRORED: {BrainState.READY, BrainState.PAUSED, BrainState.UNLOADED, BrainState.LOADING},
        BrainState.UNLOADED: {BrainState.REGISTERED, BrainState.LOADING},
    }

    def __init__(self, *, bus=None) -> None:
        self._states: Dict[str, BrainState] = {}
        self._last_changed: Dict[str, datetime] = {}
        self._notes: Dict[str, List[str]] = {}
        self._health: Dict[str, BrainHealth] = {}
        self._consecutive_failures: Dict[str, int] = {}
        self._bus = bus
        self._lock = threading.Lock()

    # ── introspection ──
    def state_of(self, brain_id: str) -> BrainState:
        with self._lock:
            return self._states.get(brain_id, BrainState.REGISTERED)

    def health_of(self, brain_id: str) -> BrainHealth:
        with self._lock:
            return self._health.get(brain_id, BrainHealth.UNKNOWN)

    def notes_of(self, brain_id: str) -> List[str]:
        with self._lock:
            return list(self._notes.get(brain_id, []))

    def last_change_at(self, brain_id: str) -> Optional[datetime]:
        with self._lock:
            return self._last_changed.get(brain_id)

    def snapshot(self) -> Dict[str, Dict[str, object]]:
        with self._lock:
            return {
                bid: {
                    "state": self._states.get(bid, BrainState.REGISTERED).value,
                    "health": self._health.get(bid, BrainHealth.UNKNOWN).value,
                    "notes": list(self._notes.get(bid, [])),
                    "last_change_at": (self._last_changed.get(bid).isoformat()
                                       if self._last_changed.get(bid) else None),
                    "consecutive_failures": self._consecutive_failures.get(bid, 0),
                }
                for bid in self._states
            }

    # ── transitions ──
    def register(self, brain_id: str) -> BrainState:
        with self._lock:
            self._states[brain_id] = BrainState.REGISTERED
            self._last_changed[brain_id] = datetime.now(timezone.utc)
            self._health[brain_id] = BrainHealth.UNKNOWN
            self._consecutive_failures[brain_id] = 0
            self._notes.setdefault(brain_id, []).append("registered")
        self._publish(brain_id, BrainState.REGISTERED, note="registered")
        return BrainState.REGISTERED

    def transition(self, brain_id: str, target: BrainState, *, note: Optional[str] = None) -> BrainState:
        with self._lock:
            current = self._states.get(brain_id, BrainState.REGISTERED)
            allowed = self._ALLOWED.get(current, set())
            if target != current and target not in allowed:
                raise BrainLifecycleError(
                    f"illegal transition {current.value} → {target.value} for '{brain_id}'"
                )
            self._states[brain_id] = target
            self._last_changed[brain_id] = datetime.now(timezone.utc)
            if note:
                self._notes.setdefault(brain_id, []).append(f"{target.value}: {note}")
            self._recompute_health(brain_id)
        self._publish(brain_id, target, note=note)
        return target

    def record_success(self, brain_id: str) -> None:
        with self._lock:
            self._consecutive_failures[brain_id] = 0
            self._health[brain_id] = BrainHealth.HEALTHY

    def record_failure(self, brain_id: str, *, error: Optional[str] = None) -> BrainState:
        settings = get_settings()
        with self._lock:
            failures = self._consecutive_failures.get(brain_id, 0) + 1
            self._consecutive_failures[brain_id] = failures
            if error:
                self._notes.setdefault(brain_id, []).append(f"error: {error}")
            self._recompute_health(brain_id)
            if failures >= settings.max_consecutive_failures_before_pause:
                # move to PAUSED (safe)
                if self._states.get(brain_id) != BrainState.PAUSED:
                    self._states[brain_id] = BrainState.PAUSED
                    self._last_changed[brain_id] = datetime.now(timezone.utc)
                    self._notes.setdefault(brain_id, []).append(
                        f"paused: {failures} consecutive failures"
                    )
                    state = BrainState.PAUSED
                else:
                    state = BrainState.PAUSED
            else:
                state = self._states.get(brain_id, BrainState.ERRORED)
        self._publish(brain_id, state, note=f"failure: {error or 'unknown'}")
        return state

    def unregister(self, brain_id: str) -> None:
        with self._lock:
            self._states.pop(brain_id, None)
            self._last_changed.pop(brain_id, None)
            self._notes.pop(brain_id, None)
            self._health.pop(brain_id, None)
            self._consecutive_failures.pop(brain_id, None)
        self._publish(brain_id, BrainState.UNLOADED, note="unregistered")

    # ── helpers ──
    def _recompute_health(self, brain_id: str) -> None:
        failures = self._consecutive_failures.get(brain_id, 0)
        if failures == 0:
            self._health[brain_id] = BrainHealth.HEALTHY
        elif failures < 3:
            self._health[brain_id] = BrainHealth.DEGRADED
        else:
            self._health[brain_id] = BrainHealth.UNHEALTHY

    def _publish(self, brain_id: str, state: BrainState, *, note: Optional[str] = None) -> None:
        if self._bus is None:
            return
        try:
            self._bus.publish_state(brain_id=brain_id, state=state, note=note)
        except Exception:  # noqa: BLE001 — never let observers break lifecycle
            pass


# ─── CapabilityEngine ─────────────────────────────────────────────────────
_PRIORITY_WEIGHT = {
    BrainPriorityTier.P0: 1.0,
    BrainPriorityTier.P1: 0.75,
    BrainPriorityTier.P2: 0.5,
    BrainPriorityTier.P3: 0.25,
}


class CapabilityEngine:
    """Ranks brains that can serve a capability, given live health + metrics."""

    def __init__(
        self,
        registry,               # BrainRegistry
        lifecycle: BrainLifecycleManager,
        metrics,                # BrainMetrics — duck-typed
    ) -> None:
        self._registry = registry
        self._lifecycle = lifecycle
        self._metrics = metrics

    def matches(self, capability_id: str) -> List[BaseBrain]:
        return self._registry.find_by_capability(capability_id)

    def score(self, brain: BaseBrain) -> float:
        stats = self._metrics.stats_of(brain.id) if self._metrics is not None else None
        priority_score = _PRIORITY_WEIGHT.get(brain.spec.priority, 0.5)
        confidence_score = (stats.average_confidence if stats and stats.calls_total else brain.metadata.confidence_baseline)
        health = self._lifecycle.health_of(brain.id)
        health_score = {
            BrainHealth.HEALTHY: 1.0, BrainHealth.DEGRADED: 0.6,
            BrainHealth.UNHEALTHY: 0.15, BrainHealth.UNKNOWN: 0.7,
        }.get(health, 0.7)
        error_penalty = 0.0
        if stats and stats.calls_total:
            error_penalty = (stats.calls_failed / stats.calls_total)
        return round(
            0.35 * priority_score
            + 0.35 * float(confidence_score)
            + 0.20 * health_score
            + 0.10 * (1.0 - error_penalty),
            4,
        )

    def rank(self, capability_id: str) -> List[Tuple[BaseBrain, float]]:
        candidates = self.matches(capability_id)
        # exclude non-ready brains except explicit READY/BUSY (BUSY still OK — queue absorbs)
        eligible: List[BaseBrain] = []
        for brain in candidates:
            state = self._lifecycle.state_of(brain.id)
            if state in (BrainState.PAUSED, BrainState.UNLOADED, BrainState.ERRORED):
                continue
            eligible.append(brain)
        scored = [(brain, self.score(brain)) for brain in eligible]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored

    def select(self, capability_id: str) -> Optional[BaseBrain]:
        ranked = self.rank(capability_id)
        if ranked:
            return ranked[0][0]
        # graceful fallback — first registered brain, or None
        all_brains = self._registry.list_brains()
        return all_brains[0] if all_brains else None
