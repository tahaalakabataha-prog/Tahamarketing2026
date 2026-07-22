"""
Executive Intelligence — Brain interfaces & registry.

The Executive does not know how brains work internally. It only knows
that a brain implements `Brain.execute(BrainRequest) → BrainResponse`
and declares its capabilities and specialties via metadata.

This module ships:
  · The abstract `Brain` base class.
  · `BrainMetadata` / `BrainRequest` / `BrainResponse` contracts.
  · A process-wide `BrainRegistry`.
  · A `NullBrain` — the ONLY built-in — which fulfils any request with
    an inert but well-formed response. Its purpose is to keep the whole
    Executive pipeline exercisable end-to-end before real brains land.
"""
from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BrainCapability(BaseModel):
    """A single capability a brain supports."""
    id: str
    name: str = ""
    description: str = ""


class BrainMetadata(BaseModel):
    id: str
    name: str
    specialty: str = ""
    description: str = ""
    capabilities: List[BrainCapability] = Field(default_factory=list)
    supported_actions: List[str] = Field(default_factory=lambda: ["analyze"])
    keywords: List[str] = Field(default_factory=list)
    confidence_baseline: float = 0.7
    version: str = "0.1.0"
    tags: List[str] = Field(default_factory=list)


class BrainRequest(BaseModel):
    """Payload the Executive sends to a brain."""
    request_id: str
    action: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    step_id: Optional[str] = None
    correlation_id: Optional[str] = None


class BrainResponse(BaseModel):
    """Payload the brain returns to the Executive."""
    brain_id: str
    step_id: Optional[str] = None
    status: str = "completed"             # "completed" | "failed" | "needs_review"
    output: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0               # 0..1
    reasoning: List[str] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ─── base class ────────────────────────────────────────────────────────────
class Brain(ABC):
    """
    Every future brain subclasses this and implements `execute()`.
    Metadata is declared once, at __init__ time.
    """

    def __init__(self, metadata: BrainMetadata) -> None:
        self._metadata = metadata

    @property
    def metadata(self) -> BrainMetadata:
        return self._metadata

    @property
    def id(self) -> str:
        return self._metadata.id

    def supports(self, capability_id: str) -> bool:
        return any(cap.id == capability_id for cap in self._metadata.capabilities)

    def matches_action(self, action: str) -> bool:
        return action in self._metadata.supported_actions

    @abstractmethod
    def execute(self, request: BrainRequest) -> BrainResponse:
        ...


# ─── registry ──────────────────────────────────────────────────────────────
class BrainRegistry:
    def __init__(self) -> None:
        self._brains: Dict[str, Brain] = {}
        self._lock = threading.Lock()

    def register(self, brain: Brain, *, overwrite: bool = False) -> Brain:
        if brain is None:
            raise ValueError("brain cannot be None")
        with self._lock:
            if brain.id in self._brains and not overwrite:
                raise ValueError(f"brain '{brain.id}' already registered")
            self._brains[brain.id] = brain
        return brain

    def unregister(self, brain_id: str) -> None:
        with self._lock:
            self._brains.pop(brain_id, None)

    def get(self, brain_id: str) -> Optional[Brain]:
        with self._lock:
            return self._brains.get(brain_id)

    def has(self, brain_id: str) -> bool:
        with self._lock:
            return brain_id in self._brains

    def list_metadata(self) -> List[BrainMetadata]:
        with self._lock:
            return [brain.metadata for brain in self._brains.values()]

    def find_by_capability(self, capability_id: str) -> List[Brain]:
        with self._lock:
            return [brain for brain in self._brains.values() if brain.supports(capability_id)]

    def find_by_keyword(self, keyword: str) -> List[Brain]:
        kw = (keyword or "").lower()
        with self._lock:
            return [
                brain for brain in self._brains.values()
                if any(kw in (k or "").lower() for k in brain.metadata.keywords)
            ]

    def clear(self) -> None:
        with self._lock:
            self._brains.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._brains)


# ─── the sole built-in brain: NullBrain ────────────────────────────────────
class NullBrain(Brain):
    """
    A safe default brain that always accepts a request and produces a
    minimal but well-formed response. Used as a fallback so the whole
    Executive pipeline can be exercised end-to-end before real brains
    land. It does no reasoning — its confidence is fixed.
    """

    def __init__(self) -> None:
        super().__init__(BrainMetadata(
            id="null_brain",
            name="Null Brain",
            specialty="fallback",
            description="Fallback brain producing echo-style responses.",
            capabilities=[BrainCapability(id="fallback", name="Fallback")],
            supported_actions=["analyze", "generate", "review", "plan", "any"],
            keywords=["fallback", "default"],
            confidence_baseline=0.5,
            tags=["builtin"],
        ))

    def execute(self, request: BrainRequest) -> BrainResponse:
        summary = str(request.inputs.get("objective") or request.inputs.get("prompt") or request.action)
        return BrainResponse(
            brain_id=self.id,
            step_id=request.step_id,
            status="completed",
            output={"summary": summary[:512], "action": request.action, "handled_by": "null_brain"},
            confidence=self.metadata.confidence_baseline,
            reasoning=[f"null_brain handled action '{request.action}'"],
        )


# ─── default registry instance ─────────────────────────────────────────────
_default_registry = BrainRegistry()
_default_registry.register(NullBrain())


def default_brain_registry() -> BrainRegistry:
    """Return the process-wide default registry (with NullBrain seeded)."""
    return _default_registry
