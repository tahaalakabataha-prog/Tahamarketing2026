"""
Provider Runtime — Contracts.

Provider-agnostic types shared across the whole `providers` package. No
concrete SDK is referenced.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


# ── Enums ────────────────────────────────────────────────────────────────────
class ProviderStatus(str, Enum):
    """Provider-level health. Distinct from CapabilityStatus (Epic 2)."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    OFFLINE = "offline"


class ProviderCapabilityKind(str, Enum):
    """
    Mirrors CapabilityKind (Epic 2) as strings — kept independent so this
    package remains self-contained. Adapters may translate freely.
    """

    LLM = "llm"
    IMAGE = "image"
    VISION = "vision"
    PDF = "pdf"
    AUDIO = "audio"
    EMBEDDING = "embedding"
    TOOL = "tool"


class RoutingStrategy(str, Enum):
    """How the router picks between candidates that satisfy the constraints."""

    PRIORITY = "priority"        # lowest metadata.priority wins
    LOWEST_COST = "lowest_cost"  # min pricing.per_1k_input_tokens
    HEALTH_AWARE = "health_aware"  # HEALTHY > DEGRADED > OFFLINE, then priority


# ── Metadata ────────────────────────────────────────────────────────────────
class PricingSpec(BaseModel):
    """Abstract pricing. Real adapters plug real numbers; router treats units
    as comparable floats."""

    per_1k_input_tokens: float = 0.0
    per_1k_output_tokens: float = 0.0
    per_image: float = 0.0
    per_minute_audio: float = 0.0


class ProviderMetadata(BaseModel):
    """Stable descriptor for a provider. Used for routing / observability."""

    model_config = ConfigDict(extra="allow")

    id: str
    provider: str  # canonical name: "openai" | "gemini" | "claude" | "openrouter" | "local"
    models: List[str] = Field(default_factory=list)
    supported_capabilities: List[ProviderCapabilityKind] = Field(default_factory=list)
    pricing: PricingSpec = Field(default_factory=PricingSpec)
    context_window: int = 0
    streaming: bool = False
    vision: bool = False
    tools: bool = False
    availability: ProviderStatus = ProviderStatus.HEALTHY
    priority: int = 100  # lower = higher preference (like nice value)
    max_rps: float = 10.0
    tags: List[str] = Field(default_factory=list)
    description: str = ""


# ── Request / Response ──────────────────────────────────────────────────────
class ProviderRequest(BaseModel):
    """Uniform envelope handed to any provider adapter."""

    request_id: str = Field(default_factory=lambda: uuid4().hex)
    provider_id: Optional[str] = None
    capability: ProviderCapabilityKind = ProviderCapabilityKind.LLM
    model: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
    max_tokens: Optional[int] = None
    timeout: float = 30.0
    stream: bool = False
    correlation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProviderResponse(BaseModel):
    """Uniform response. Never provider-specific."""

    request_id: str
    provider_id: str
    provider: str
    model: Optional[str] = None
    capability: ProviderCapabilityKind = ProviderCapabilityKind.LLM
    status: ProviderStatus = ProviderStatus.HEALTHY
    output: Dict[str, Any] = Field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    cost: float = 0.0
    error: Optional[str] = None
    retry_count: int = 0
    trace: List[Dict[str, Any]] = Field(default_factory=list)


# ── Health ──────────────────────────────────────────────────────────────────
class ProviderHealthReport(BaseModel):
    """Single-provider health probe result."""

    provider_id: str
    provider: str
    status: ProviderStatus
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    latency_ms: float = 0.0
    success_rate: float = 1.0
    consecutive_failures: int = 0
    message: str = ""


class AggregateHealthReport(BaseModel):
    """Health rollup across the whole registry."""

    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    total: int = 0
    healthy: int = 0
    degraded: int = 0
    offline: int = 0
    reports: List[ProviderHealthReport] = Field(default_factory=list)

    @property
    def status(self) -> ProviderStatus:
        if self.total == 0 or self.healthy == 0:
            return ProviderStatus.OFFLINE if self.total > 0 else ProviderStatus.DEGRADED
        if self.offline > 0 or self.degraded > 0:
            return ProviderStatus.DEGRADED
        return ProviderStatus.HEALTHY
