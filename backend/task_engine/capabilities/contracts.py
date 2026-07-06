"""
Provider-agnostic Capability contracts.

These types are the ONLY surface the Task Engine talks to. A future runtime
that plugs in real providers implements one of the abstract interfaces
declared in `interfaces.py` — it never touches the engine directly.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


# ── Enums ────────────────────────────────────────────────────────────────────
class CapabilityStatus(str, Enum):
    """Runtime status of a capability. Independent of Task lifecycle."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"
    ERROR = "error"


class CapabilityKind(str, Enum):
    """The kind of work a capability performs. Extendable in V2 without
    touching the engine (register the enum value and provide an interface)."""

    LLM = "llm"
    IMAGE = "image"
    VISION = "vision"
    PDF = "pdf"
    AUDIO = "audio"
    EMBEDDING = "embedding"
    TOOL = "tool"


# ── IO Shapes ────────────────────────────────────────────────────────────────
class CapabilityMetadata(BaseModel):
    """
    Stable, provider-agnostic descriptor for a Capability.

    Every field here is required by the runtime for scheduling / cost /
    routing / observability — no free-form dictionaries.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    version: str = "1.0"
    kind: CapabilityKind
    provider: str = "mock"  # e.g. "mock", "openai", "gemini"; never inspected for control flow.
    supported_tasks: List[str] = Field(default_factory=list)
    supported_modes: List[str] = Field(default_factory=lambda: ["sync"])
    cost_estimation: float = 0.0  # abstract units; runtime interprets as needed
    timeout: float = 30.0  # seconds
    streaming_support: bool = False
    tags: List[str] = Field(default_factory=list)
    description: str = ""


class CapabilityRequest(BaseModel):
    """
    Uniform request envelope. Every capability accepts a `CapabilityRequest`
    and returns a `CapabilityResponse`. Kind-specific interfaces further
    constrain the payload shape (see `interfaces.py`).
    """

    request_id: str = Field(default_factory=lambda: uuid4().hex)
    capability_id: Optional[str] = None
    task_id: Optional[str] = None
    kind: Optional[CapabilityKind] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    mode: str = "sync"
    timeout: Optional[float] = None
    correlation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class CapabilityResponse(BaseModel):
    """
    Uniform response envelope. Never provider-specific.
    """

    request_id: str
    capability_id: str
    kind: CapabilityKind
    status: CapabilityStatus = CapabilityStatus.AVAILABLE
    output: Dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    cost: float = 0.0
    confidence: float = 0.0
    error: Optional[str] = None
    trace: List[Dict[str, Any]] = Field(default_factory=list)


class HealthCheckResult(BaseModel):
    """Result of a capability self-check."""

    capability_id: str
    status: CapabilityStatus
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    latency_ms: float = 0.0
    message: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)
