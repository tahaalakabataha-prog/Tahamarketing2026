"""
Brain Framework — Registry.

Framework's own registry. Mirrors every registration into
`executive.default_brain_registry()` so brains registered here are
automatically usable by Executive's `BrainSelector` — the two systems
never drift.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional

from executive import default_brain_registry

from .base import BaseBrain
from .config import get_settings
from .contracts import BrainSpec


class BrainRegistrationError(Exception):
    pass


class BrainRegistry:
    def __init__(self) -> None:
        self._brains: Dict[str, BaseBrain] = {}
        self._specs: Dict[str, BrainSpec] = {}
        self._lock = threading.Lock()

    # ── registration ──
    def register(self, brain: BaseBrain, *, overwrite: bool = False) -> BaseBrain:
        if brain is None or not isinstance(brain, BaseBrain):
            raise BrainRegistrationError("only BaseBrain (or subclass) instances can be registered")
        with self._lock:
            if brain.id in self._brains and not overwrite:
                raise BrainRegistrationError(f"brain '{brain.id}' already registered")
            self._brains[brain.id] = brain
            spec = brain.spec.model_copy(update={"registered_at": datetime.now(timezone.utc)})
            self._specs[brain.id] = spec
        # mirror into Executive's registry when configured
        if get_settings().auto_register_to_executive:
            try:
                default_brain_registry().register(brain, overwrite=True)
            except Exception:  # noqa: BLE001 — never block a registration for mirroring
                pass
        return brain

    def unregister(self, brain_id: str) -> None:
        with self._lock:
            self._brains.pop(brain_id, None)
            self._specs.pop(brain_id, None)
        try:
            default_brain_registry().unregister(brain_id)
        except Exception:  # noqa: BLE001
            pass

    def clear(self) -> None:
        with self._lock:
            self._brains.clear()
            self._specs.clear()

    # ── query ──
    def has(self, brain_id: str) -> bool:
        with self._lock:
            return brain_id in self._brains

    def get(self, brain_id: str) -> Optional[BaseBrain]:
        with self._lock:
            return self._brains.get(brain_id)

    def spec_of(self, brain_id: str) -> Optional[BrainSpec]:
        with self._lock:
            return self._specs.get(brain_id)

    def list_ids(self) -> List[str]:
        with self._lock:
            return sorted(self._brains.keys())

    def list_specs(self) -> List[BrainSpec]:
        with self._lock:
            return list(self._specs.values())

    def list_brains(self) -> List[BaseBrain]:
        with self._lock:
            return list(self._brains.values())

    def find_by_capability(self, capability_id: str) -> List[BaseBrain]:
        with self._lock:
            return [b for b in self._brains.values() if b.supports(capability_id)]

    def find_by_action(self, action: str) -> List[BaseBrain]:
        with self._lock:
            return [b for b in self._brains.values() if b.matches_action(action)]

    def find_by_tag(self, tag: str) -> List[BaseBrain]:
        target = (tag or "").lower()
        with self._lock:
            return [b for b in self._brains.values()
                    if any(target == (t or "").lower() for t in (b.spec.tags + b.metadata.tags))]

    def size(self) -> int:
        with self._lock:
            return len(self._brains)


# ─── process-wide instance ─────────────────────────────────────────────────
_default_registry = BrainRegistry()


def default_registry() -> BrainRegistry:
    return _default_registry
