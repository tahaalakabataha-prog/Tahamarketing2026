"""
Capability Registry.

Owns a set of capabilities in-memory. Provides:
  · register / replace / unregister
  · lookup by id / kind / supported_task
  · aggregate health check
  · dependency injection helpers

Provider-agnostic — the registry only sees `BaseCapability` instances.
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional

from .base import BaseCapability
from .contracts import CapabilityKind, CapabilityStatus, HealthCheckResult


class CapabilityRegistry:
    def __init__(self) -> None:
        self._by_id: Dict[str, BaseCapability] = {}

    # ── mutation ──
    def register(self, capability: BaseCapability) -> BaseCapability:
        if capability.id in self._by_id:
            raise ValueError(f"Capability '{capability.id}' is already registered.")
        self._by_id[capability.id] = capability
        return capability

    def replace(self, capability: BaseCapability) -> BaseCapability:
        """Idempotent — swap or insert."""
        self._by_id[capability.id] = capability
        return capability

    def unregister(self, capability_id: str) -> None:
        self._by_id.pop(capability_id, None)

    def clear(self) -> None:
        self._by_id.clear()

    # ── query ──
    def has(self, capability_id: str) -> bool:
        return capability_id in self._by_id

    def get(self, capability_id: str) -> Optional[BaseCapability]:
        return self._by_id.get(capability_id)

    def require(self, capability_id: str) -> BaseCapability:
        capability = self._by_id.get(capability_id)
        if capability is None:
            raise KeyError(f"Capability '{capability_id}' is not registered.")
        return capability

    def list(self) -> List[BaseCapability]:
        return list(self._by_id.values())

    def by_kind(self, kind: CapabilityKind) -> List[BaseCapability]:
        return [c for c in self._by_id.values() if c.kind == kind]

    def by_supported_task(self, task_id: str) -> List[BaseCapability]:
        return [c for c in self._by_id.values() if task_id in c.metadata.supported_tasks]

    def available(self) -> List[BaseCapability]:
        return [c for c in self._by_id.values() if c.status == CapabilityStatus.AVAILABLE]

    # ── selection ──
    def resolve_first(
        self,
        *,
        capability_id: Optional[str] = None,
        kind: Optional[CapabilityKind] = None,
        task_id: Optional[str] = None,
        prefer_available: bool = True,
    ) -> Optional[BaseCapability]:
        """
        Deterministic selection:
          1. Explicit `capability_id` wins.
          2. Then filter by `kind` and/or `task_id`.
          3. Return the first AVAILABLE match (unless `prefer_available=False`).
        """
        if capability_id is not None:
            return self._by_id.get(capability_id)
        candidates: Iterable[BaseCapability] = self._by_id.values()
        if kind is not None:
            candidates = [c for c in candidates if c.kind == kind]
        if task_id is not None:
            candidates = [c for c in candidates if task_id in c.metadata.supported_tasks]
        candidates = list(candidates)
        if not candidates:
            return None
        if prefer_available:
            for candidate in candidates:
                if candidate.status == CapabilityStatus.AVAILABLE:
                    return candidate
        return candidates[0]

    # ── health ──
    def health_check_all(self) -> List[HealthCheckResult]:
        return [capability.health_check() for capability in self._by_id.values()]

    def status_summary(self) -> Dict[str, int]:
        summary: Dict[str, int] = {}
        for capability in self._by_id.values():
            key = capability.status.value
            summary[key] = summary.get(key, 0) + 1
        return summary

    # ── DI helpers ──
    def register_many(self, capabilities: Iterable[BaseCapability]) -> None:
        for capability in capabilities:
            self.register(capability)

    def build_selector(self) -> Callable[[str], Optional[BaseCapability]]:
        """Return a closure suitable to hand to executors / planners."""
        return lambda capability_id: self._by_id.get(capability_id)
