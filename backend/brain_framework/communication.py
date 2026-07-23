"""
Brain Framework — Communication Bus + Collaboration Engine + Conflict Resolver.

Three components that let brains talk to each other and to the framework:

  · `CommunicationBus`     — thread-safe pub/sub with a ring buffer of
                             recent messages. Topics are strings.
  · `ConflictResolver`     — takes a list of `ParticipantResult`s and
                             picks a winner or flags conflicts.
  · `CollaborationEngine`  — fan-out to several brains, then resolve.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from statistics import median
from typing import Any, Callable, Deque, Dict, List, Optional

from .base import BaseBrain
from .config import get_settings
from .contracts import (
    BrainPriorityTier,
    BrainState,
    BusMessage,
    CollaborationRequest,
    CollaborationResult,
    MessageKind,
    ParticipantResult,
)

Subscriber = Callable[[BusMessage], None]


# ─── CommunicationBus ─────────────────────────────────────────────────────
class CommunicationBus:
    def __init__(self, *, buffer_size: Optional[int] = None) -> None:
        cap = buffer_size if buffer_size is not None else get_settings().bus_buffer_size
        self._buffer: Deque[BusMessage] = deque(maxlen=max(1, int(cap)))
        self._subscribers: Dict[str, List[Subscriber]] = {}
        self._global_subscribers: List[Subscriber] = []
        self._lock = threading.Lock()

    # ── publish ──
    def publish(
        self, topic: str, payload: Dict[str, Any], *,
        sender: str = "framework", kind: MessageKind = MessageKind.EVENT,
        correlation_id: Optional[str] = None,
    ) -> BusMessage:
        message = BusMessage(
            kind=kind, topic=topic, sender=sender, payload=payload,
            correlation_id=correlation_id,
        )
        with self._lock:
            self._buffer.append(message)
            topic_subs = list(self._subscribers.get(topic, []))
            global_subs = list(self._global_subscribers)
        for subscriber in topic_subs + global_subs:
            try:
                subscriber(message)
            except Exception:  # noqa: BLE001
                pass
        return message

    def publish_state(self, brain_id: str, state: BrainState, *, note: Optional[str] = None) -> BusMessage:
        return self.publish(
            topic=f"brain.state.{state.value}",
            payload={"brain_id": brain_id, "state": state.value, "note": note},
            sender=brain_id, kind=MessageKind.EVENT,
        )

    # ── subscribe ──
    def subscribe(self, topic: str, subscriber: Subscriber) -> None:
        with self._lock:
            self._subscribers.setdefault(topic, []).append(subscriber)

    def subscribe_all(self, subscriber: Subscriber) -> None:
        with self._lock:
            self._global_subscribers.append(subscriber)

    def unsubscribe(self, topic: str, subscriber: Subscriber) -> None:
        with self._lock:
            subs = self._subscribers.get(topic)
            if subs and subscriber in subs:
                subs.remove(subscriber)

    # ── query ──
    def tail(self, *, limit: int = 100, topic: Optional[str] = None) -> List[BusMessage]:
        with self._lock:
            snapshot = list(self._buffer)
        snapshot.reverse()
        if topic:
            snapshot = [m for m in snapshot if m.topic == topic]
        return snapshot[: max(1, min(limit, len(snapshot) or 1))]

    def size(self) -> int:
        with self._lock:
            return len(self._buffer)

    def clear(self) -> None:
        with self._lock:
            self._buffer.clear()


# ─── ConflictResolver ─────────────────────────────────────────────────────
class ConflictResolver:
    def __init__(self, *, confidence_gap: Optional[float] = None) -> None:
        self._gap = confidence_gap if confidence_gap is not None else get_settings().conflict_confidence_gap

    def resolve(self, participants: List[ParticipantResult]) -> Dict[str, Any]:
        """Return {winner_brain_id, aggregated_output, conflicts, reasoning}."""
        successful = [p for p in participants if p.status == "completed" and not p.errors]
        conflicts: List[Dict[str, Any]] = []
        reasoning: List[str] = []
        if not successful:
            reasoning.append("no successful participants")
            return {
                "winner_brain_id": None,
                "aggregated_output": {},
                "conflicts": [{"reason": "no successful participants"}],
                "reasoning": reasoning,
            }

        # Highest confidence wins iff gap > threshold; else flag conflict.
        successful.sort(key=lambda p: p.confidence, reverse=True)
        top = successful[0]
        runner_up = successful[1] if len(successful) > 1 else None
        winner_id = top.brain_id
        aggregated: Dict[str, Any] = dict(top.output)

        if runner_up is not None and (top.confidence - runner_up.confidence) < self._gap:
            conflicts.append({
                "reason": "close_confidence",
                "top": {"brain_id": top.brain_id, "confidence": top.confidence},
                "runner_up": {"brain_id": runner_up.brain_id, "confidence": runner_up.confidence},
                "gap": round(top.confidence - runner_up.confidence, 4),
            })
            reasoning.append("close_confidence — merged both outputs")
            merged = {"__conflict__": True, "sources": []}
            for p in successful[:2]:
                merged["sources"].append({
                    "brain_id": p.brain_id, "confidence": p.confidence,
                    "output": p.output,
                })
            aggregated = merged

        # Report any structural disagreements on top-level keys.
        top_keys = set(top.output.keys())
        for other in successful[1:]:
            missing = top_keys.difference(other.output.keys())
            extra = set(other.output.keys()).difference(top_keys)
            if missing or extra:
                conflicts.append({
                    "reason": "key_disagreement",
                    "brain_id": other.brain_id,
                    "missing_from_other": sorted(missing),
                    "extra_in_other": sorted(extra),
                })

        reasoning.append(f"winner={winner_id} (confidence={top.confidence:.4f})")
        median_conf = median([p.confidence for p in successful])
        reasoning.append(f"median_confidence={median_conf:.4f}")
        return {
            "winner_brain_id": winner_id,
            "aggregated_output": aggregated,
            "conflicts": conflicts,
            "reasoning": reasoning,
        }


# ─── CollaborationEngine ─────────────────────────────────────────────────
class CollaborationEngine:
    """Fan out a task to multiple brains and merge results."""

    def __init__(
        self,
        *,
        registry,                              # BrainRegistry (duck-typed)
        runtime,                               # BrainRuntime  (duck-typed)
        bus: Optional[CommunicationBus] = None,
        resolver: Optional[ConflictResolver] = None,
    ) -> None:
        self._registry = registry
        self._runtime = runtime
        self._bus = bus
        self._resolver = resolver or ConflictResolver()

    def collaborate(self, request: CollaborationRequest) -> CollaborationResult:
        strategy = request.strategy or get_settings().default_collaboration_strategy
        brains: List[BaseBrain] = []
        for brain_id in request.participants:
            brain = self._registry.get(brain_id)
            if brain is not None:
                brains.append(brain)

        # Parallel execution is only sensible for aggregate / vote strategies —
        # "first_success" is inherently short-circuit and stays sequential.
        if request.parallel and strategy != "first_success":
            participants = self._execute_parallel(brains, request)
        else:
            participants = self._execute_sequential(brains, request, strategy)

        if self._bus:
            self._bus.publish(
                topic="brain.collaboration.completed",
                payload={"request_id": request.request_id, "participants": len(participants),
                         "mode": "parallel" if request.parallel and strategy != "first_success" else "sequential"},
                sender="framework", kind=MessageKind.EVENT,
                correlation_id=request.correlation_id,
            )

        # ── strategy resolution ──
        if strategy == "vote":
            resolved = self._vote(participants)
        elif strategy == "first_success":
            first = next((p for p in participants if p.status == "completed" and not p.errors), None)
            resolved = {
                "winner_brain_id": first.brain_id if first else None,
                "aggregated_output": first.output if first else {},
                "conflicts": [],
                "reasoning": [f"strategy=first_success, winner={first.brain_id if first else 'none'}"],
            }
        else:  # aggregate
            resolved = self._resolver.resolve(participants)

        return CollaborationResult(
            request_id=request.request_id, strategy=strategy,
            participants=participants,
            winner_brain_id=resolved.get("winner_brain_id"),
            aggregated_output=resolved.get("aggregated_output", {}),
            conflicts=resolved.get("conflicts", []),
            reasoning=resolved.get("reasoning", []),
        )

    # ── execution strategies ──
    def _execute_sequential(
        self, brains: List[BaseBrain], request: CollaborationRequest, strategy: str,
    ) -> List[ParticipantResult]:
        participants: List[ParticipantResult] = []
        for brain in brains:
            started = time.perf_counter()
            response = self._runtime.run(brain, action=request.action,
                                         inputs=request.inputs, context=request.context,
                                         correlation_id=request.correlation_id)
            latency = round((time.perf_counter() - started) * 1000.0, 2)
            participants.append(ParticipantResult(
                brain_id=brain.id, status=response.status,
                output=response.output or {}, confidence=response.confidence,
                latency_ms=latency, errors=list(response.errors or []),
                reasoning=list(response.reasoning or []),
            ))
            if strategy == "first_success" and response.status == "completed" and not response.errors:
                break
        return participants

    def _execute_parallel(
        self, brains: List[BaseBrain], request: CollaborationRequest,
    ) -> List[ParticipantResult]:
        from concurrent.futures import ThreadPoolExecutor
        if not brains:
            return []
        max_workers = request.max_workers or min(len(brains), 8)
        max_workers = max(1, int(max_workers))
        # Preserve participant order so callers can correlate positions.
        results: Dict[str, ParticipantResult] = {}

        def _run_one(brain: BaseBrain) -> ParticipantResult:
            started = time.perf_counter()
            response = self._runtime.run(brain, action=request.action,
                                         inputs=request.inputs, context=request.context,
                                         correlation_id=request.correlation_id)
            latency = round((time.perf_counter() - started) * 1000.0, 2)
            return ParticipantResult(
                brain_id=brain.id, status=response.status,
                output=response.output or {}, confidence=response.confidence,
                latency_ms=latency, errors=list(response.errors or []),
                reasoning=list(response.reasoning or []),
            )

        with ThreadPoolExecutor(max_workers=max_workers,
                                thread_name_prefix="collab") as pool:
            future_map = {pool.submit(_run_one, b): b for b in brains}
            for future, brain in future_map.items():
                try:
                    results[brain.id] = future.result()
                except Exception as error:  # noqa: BLE001
                    results[brain.id] = ParticipantResult(
                        brain_id=brain.id, status="failed", output={},
                        confidence=0.0, latency_ms=0.0,
                        errors=[str(error)],
                        reasoning=[f"executor crash: {type(error).__name__}: {error}"],
                    )
        # Rebuild in original participant order.
        return [results[b.id] for b in brains if b.id in results]

    def _vote(self, participants: List[ParticipantResult]) -> Dict[str, Any]:
        successful = [p for p in participants if p.status == "completed" and not p.errors]
        if not successful:
            return {"winner_brain_id": None, "aggregated_output": {}, "conflicts": [], "reasoning": ["no votes"]}
        # Vote on the top-level "decision" or "recommendation" field, else pick highest confidence.
        buckets: Dict[str, List[ParticipantResult]] = {}
        for p in successful:
            key = str(p.output.get("decision") or p.output.get("recommendation") or "")
            buckets.setdefault(key, []).append(p)
        winner_key = max(buckets, key=lambda k: len(buckets[k]))
        winners = buckets[winner_key]
        winners.sort(key=lambda p: p.confidence, reverse=True)
        top = winners[0]
        return {
            "winner_brain_id": top.brain_id,
            "aggregated_output": top.output,
            "conflicts": [{"reason": "vote", "buckets": {k: [p.brain_id for p in v] for k, v in buckets.items()}}],
            "reasoning": [f"vote winner={top.brain_id} (bucket size={len(winners)})"],
        }
