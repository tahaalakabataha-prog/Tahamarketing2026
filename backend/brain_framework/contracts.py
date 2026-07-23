"""
Brain Framework — Public contracts.

Framework-level Pydantic shapes that sit ON TOP OF `executive.BrainMetadata`.
Every brain registered with the framework is described by a `BrainSpec`
which extends the metadata with runtime concerns (version, folder path,
dependencies, tags, priority, budget, health).
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from executive import BrainMetadata


# ─── enums ──────────────────────────────────────────────────────────────────
class BrainState(str, Enum):
    """Lifecycle states — set by `BrainLifecycleManager`."""
    REGISTERED = "registered"    # metadata known, not yet initialised
    LOADING = "loading"          # loader is instantiating the brain
    READY = "ready"              # accepting requests
    BUSY = "busy"                # currently executing
    PAUSED = "paused"            # temporarily disabled
    ERRORED = "errored"          # last operation raised
    UNLOADED = "unloaded"        # deliberately removed


class BrainPriorityTier(str, Enum):
    P0 = "p0"     # mission-critical (Executive, Company)
    P1 = "p1"     # primary (Customer, Market, Sales, Content, Strategy)
    P2 = "p2"     # secondary (Creative, Analytics)
    P3 = "p3"     # background (Learning, Diagnostics)


class BrainHealth(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class MessageKind(str, Enum):
    REQUEST = "request"
    RESPONSE = "response"
    EVENT = "event"
    BROADCAST = "broadcast"


# ─── spec + registration ────────────────────────────────────────────────────
class BrainSpec(BaseModel):
    """The public description of a brain in the framework's registry."""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    metadata: BrainMetadata
    version: str = "0.1.0"
    priority: BrainPriorityTier = BrainPriorityTier.P1
    folder: Optional[str] = None                       # discovery source
    dependencies: List[str] = Field(default_factory=list)  # other brain ids
    tags: List[str] = Field(default_factory=list)
    max_concurrency: int = 1
    max_budget_usd_per_call: Optional[float] = None
    autoload: bool = True
    registered_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class BrainStats(BaseModel):
    """Rolling counters — updated by `BrainMetrics`."""
    brain_id: str
    calls_total: int = 0
    calls_success: int = 0
    calls_failed: int = 0
    calls_needs_review: int = 0
    total_latency_ms: float = 0.0
    total_confidence: float = 0.0
    last_latency_ms: float = 0.0
    last_confidence: float = 0.0
    last_status: Optional[str] = None
    last_error: Optional[str] = None
    last_executed_at: Optional[datetime] = None

    @property
    def average_latency_ms(self) -> float:
        return round(self.total_latency_ms / self.calls_total, 2) if self.calls_total else 0.0

    @property
    def average_confidence(self) -> float:
        return round(self.total_confidence / self.calls_total, 4) if self.calls_total else 0.0

    @property
    def success_rate(self) -> float:
        return round(self.calls_success / self.calls_total, 4) if self.calls_total else 0.0


class BrainStatus(BaseModel):
    """A single row in `/api/brains/status` — combines spec + state + stats."""
    brain_id: str
    state: BrainState
    health: BrainHealth
    priority: BrainPriorityTier
    version: str
    stats: BrainStats
    notes: List[str] = Field(default_factory=list)
    last_state_change_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ─── communication ─────────────────────────────────────────────────────────
class BusMessage(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: MessageKind
    topic: str
    sender: str                              # brain_id | "framework" | "executive"
    payload: Dict[str, Any] = Field(default_factory=dict)
    correlation_id: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ─── collaboration ──────────────────────────────────────────────────────────
class CollaborationRequest(BaseModel):
    """Fan-out request: run several brains in parallel on the same task."""
    request_id: str = Field(default_factory=lambda: uuid4().hex)
    action: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    participants: List[str] = Field(default_factory=list)   # brain ids
    strategy: str = "aggregate"                             # "aggregate" | "vote" | "first_success"
    parallel: bool = False                                   # execute participants concurrently
    max_workers: Optional[int] = None                        # concurrency cap when parallel=True
    correlation_id: Optional[str] = None


class ParticipantResult(BaseModel):
    brain_id: str
    status: str
    output: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0
    latency_ms: float = 0.0
    errors: List[str] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)


class CollaborationResult(BaseModel):
    request_id: str
    strategy: str
    participants: List[ParticipantResult] = Field(default_factory=list)
    winner_brain_id: Optional[str] = None
    aggregated_output: Dict[str, Any] = Field(default_factory=dict)
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)


# ─── queue / scheduling ─────────────────────────────────────────────────────
class QueuedTask(BaseModel):
    task_id: str = Field(default_factory=lambda: uuid4().hex)
    brain_id: str
    action: str
    inputs: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    priority: BrainPriorityTier = BrainPriorityTier.P1
    enqueued_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    status: str = "queued"                   # "queued" | "running" | "completed" | "failed"
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
