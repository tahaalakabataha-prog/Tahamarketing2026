"""
Company Brain — Registration helpers.

Boot-time wiring:
  · `register_company_brain(manager)` installs a `CompanyBrain` instance
    into the given `BrainManager` (which mirrors into Executive's registry).
  · `default_brain()` returns a process-wide singleton, creating and
    registering it on first call.
  · `reset_default_brain()` is for tests.

Nothing here modifies the knowledge files on disk.
"""
from __future__ import annotations

import threading
from typing import Optional

from brain_framework import BrainManager, get_manager

from .brain import COMPANY_BRAIN_ID, CompanyBrain


_lock = threading.Lock()
_default: Optional[CompanyBrain] = None


def register_company_brain(
    manager: Optional[BrainManager] = None,
    *,
    overwrite: bool = False,
) -> CompanyBrain:
    """
    Install a fresh `CompanyBrain` into the framework's `BrainManager`.
    Idempotent: if already registered, returns the existing instance
    unless `overwrite=True`.
    """
    mgr = manager or get_manager()
    existing = mgr.registry.get(COMPANY_BRAIN_ID)
    global _default
    if existing is not None and not overwrite:
        # Ensure singleton points at the live instance too.
        with _lock:
            if isinstance(existing, CompanyBrain):
                _default = existing
        return existing  # type: ignore[return-value]

    brain = CompanyBrain()
    mgr.register(brain, overwrite=True, folder="knowledge/brains")
    with _lock:
        _default = brain
    return brain


def default_brain() -> CompanyBrain:
    """Return the process-wide CompanyBrain, registering on first call."""
    global _default
    with _lock:
        current = _default
    if current is None:
        return register_company_brain()
    return current


def reset_default_brain() -> None:
    """For tests only — drops the singleton reference."""
    global _default
    with _lock:
        _default = None
