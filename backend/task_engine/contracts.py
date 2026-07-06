"""
Task Engine Contracts (V2 foundation)

All types here are stable, provider-agnostic, and free of any V1 coupling.
They are the same contracts that the future AI Runtime will consume.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


# ── Enums ────────────────────────────────────────────────────────────────────
class TaskStatus(str, Enum):
    """Canonical Task lifecycle states."""

    CREATED = "created"
    VALIDATED = "validated"
    PLANNED = "planned"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"


class TaskExecutionMode(str, Enum):
    """How a Task expects to be executed."""

    SYNC = "sync"
    ASYNC = "async"
    STREAMING = "streaming"
    BATCH = "batch"


class TaskPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class TaskCategory(str, Enum):
    """High-level classification. Extendable in V2 (image/design/video/pdf/audio)."""

    CUSTOMER = "customer"
    MARKET = "market"
    RECOMMENDATION = "recommendation"
    GROWTH = "growth"
    SALES = "sales"
    CAMPAIGN = "campaign"
    CONTENT = "content"
    IMAGE = "image"
    DESIGN = "design"
    VIDEO = "video"
    PDF = "pdf"
    AUDIO = "audio"
    GENERIC = "generic"


# ── Metadata / IO Shapes ─────────────────────────────────────────────────────
class TaskInput(BaseModel):
    """A single required input on a Task Definition."""

    name: str
    kind: str = "string"  # string | number | list | dict | binary | url
    required: bool = True
    description: str = ""
    default: Optional[Any] = None


class TaskOutput(BaseModel):
    """A single expected output on a Task Definition."""

    name: str
    kind: str = "string"
    description: str = ""


class TaskMetadata(BaseModel):
    """Free-form metadata bag. Never referenced for control flow."""

    model_config = ConfigDict(extra="allow")

    version: str = "1.0"
    tags: List[str] = Field(default_factory=list)
    owner: str = "task-engine"
    documentation_url: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


# ── Definition ───────────────────────────────────────────────────────────────
class TaskDefinition(BaseModel):
    """Static Task specification stored in the registry."""

    id: str
    name: str
    category: TaskCategory
    intent: str
    required_capabilities: List[str] = Field(default_factory=list)
    required_inputs: List[TaskInput] = Field(default_factory=list)
    expected_outputs: List[TaskOutput] = Field(default_factory=list)
    execution_mode: TaskExecutionMode = TaskExecutionMode.SYNC
    priority: TaskPriority = TaskPriority.NORMAL
    confidence: float = 0.0  # Baseline confidence expected from this task type.
    metadata: TaskMetadata = Field(default_factory=TaskMetadata)


# ── Request / Context ────────────────────────────────────────────────────────
class TaskRequest(BaseModel):
    """A single request into the engine. Provider-agnostic."""

    task_id: Optional[str] = None  # If None → engine picks by intent inference.
    intent: Optional[str] = None
    input: Dict[str, Any] = Field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    execution_mode: TaskExecutionMode = TaskExecutionMode.SYNC
    correlation_id: Optional[str] = None
    metadata: TaskMetadata = Field(default_factory=TaskMetadata)


class TaskContext(BaseModel):
    """Runtime container carried through the lifecycle."""

    run_id: str = Field(default_factory=lambda: uuid4().hex)
    correlation_id: Optional[str] = None
    definition: TaskDefinition
    request: TaskRequest
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    validated_inputs: Dict[str, Any] = Field(default_factory=dict)
    reasoning: List[str] = Field(default_factory=list)
    accumulator: Dict[str, Any] = Field(default_factory=dict)


# ── Execution Plan ───────────────────────────────────────────────────────────
class ExecutionStep(BaseModel):
    order: int
    capability_id: str
    description: str = ""
    depends_on: List[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    run_id: str
    task_id: str
    intent: str
    steps: List[ExecutionStep] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)
    estimated_confidence: float = 0.0


# ── Execution / Trace / Result ───────────────────────────────────────────────
class TaskTraceEvent(BaseModel):
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    status: TaskStatus
    message: str = ""
    detail: Dict[str, Any] = Field(default_factory=dict)


class TaskTrace(BaseModel):
    run_id: str
    events: List[TaskTraceEvent] = Field(default_factory=list)

    def append(self, status: TaskStatus, message: str = "", detail: Optional[Dict[str, Any]] = None) -> None:
        self.events.append(TaskTraceEvent(status=status, message=message, detail=detail or {}))


class TaskExecution(BaseModel):
    """Runtime record of a single Task execution."""

    run_id: str
    task_id: str
    status: TaskStatus = TaskStatus.CREATED
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    plan: Optional[ExecutionPlan] = None
    trace: TaskTrace = Field(default_factory=lambda: TaskTrace(run_id=uuid4().hex))
    errors: List[Dict[str, Any]] = Field(default_factory=list)

    def transition(self, status: TaskStatus, message: str = "", detail: Optional[Dict[str, Any]] = None) -> None:
        self.status = status
        self.updated_at = datetime.now(timezone.utc)
        if status in {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.NEEDS_REVIEW}:
            self.completed_at = self.updated_at
        self.trace.append(status, message, detail)


class TaskResult(BaseModel):
    """Final artifact returned from the engine."""

    run_id: str
    task_id: str
    status: TaskStatus
    output: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0
    executed_capabilities: List[str] = Field(default_factory=list)
    failed_capabilities: List[str] = Field(default_factory=list)
    next_actions: List[str] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)
    errors: List[Dict[str, Any]] = Field(default_factory=list)
    trace: TaskTrace


class TaskSummary(BaseModel):
    """Compact projection suitable for lists / dashboards."""

    run_id: str
    task_id: str
    status: TaskStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    confidence: float = 0.0
    intent: str = ""
    category: TaskCategory = TaskCategory.GENERIC
