"""
Executive Intelligence — Public contracts.

All the Pydantic shapes the Executive layer produces and consumes. The
Executive is the top-level orchestrator of Marketing OS: it receives a
raw request, understands it, plans, chooses brains, executes, evaluates,
retries if needed, and approves before returning to the caller.

Nothing here talks to the network. This module is purely data.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


# ─── enums ──────────────────────────────────────────────────────────────────
class TaskCategory(str, Enum):
    ANALYSIS = "analysis"
    STRATEGY = "strategy"
    CONTENT = "content"
    CAMPAIGN = "campaign"
    CREATIVE = "creative"
    OPERATIONS = "operations"
    RESEARCH = "research"
    ADVISORY = "advisory"
    UNKNOWN = "unknown"


class Priority(str, Enum):
    P0 = "p0"       # do-now, blocking
    P1 = "p1"       # this session
    P2 = "p2"       # scheduled
    P3 = "p3"       # backlog


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class StrategyId(str, Enum):
    FAST_TRACK = "fast_track"           # single brain, minimum steps
    STANDARD = "standard"               # normal multi-brain flow
    DEEP_RESEARCH = "deep_research"     # extra research + validation
    CREATIVE_FIRST = "creative_first"   # brainstorm before analysis
    CONSERVATIVE = "conservative"       # low-risk, high-confidence only


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    NEEDS_REVIEW = "needs_review"


class ExecutiveStatus(str, Enum):
    RECEIVED = "received"
    ANALYZING = "analyzing"
    PLANNING = "planning"
    EXECUTING = "executing"
    EVALUATING = "evaluating"
    RETRYING = "retrying"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class ApprovalStatus(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVIEW = "needs_review"
    AUTO_APPROVED = "auto_approved"


# ─── request / analysis ─────────────────────────────────────────────────────
class ExecutiveRequest(BaseModel):
    """The raw request the Executive receives from any upstream caller."""
    model_config = ConfigDict(extra="ignore")

    request_id: str = Field(default_factory=lambda: uuid4().hex)
    objective: str
    context: Dict[str, Any] = Field(default_factory=dict)
    constraints: List[str] = Field(default_factory=list)
    priority_hint: Optional[Priority] = None
    correlation_id: Optional[str] = None
    session_id: Optional[str] = None
    conversation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dry_run: bool = False                # if True, plan+return, do not execute


class AnalyzedTask(BaseModel):
    request_id: str
    category: TaskCategory
    normalized_objective: str
    entities: Dict[str, Any] = Field(default_factory=dict)
    detected_intent: str = "unknown"
    keywords: List[str] = Field(default_factory=list)
    required_capabilities: List[str] = Field(default_factory=list)
    complexity_score: float = 0.0        # 0..1
    ambiguity_score: float = 0.0         # 0..1
    reasoning: List[str] = Field(default_factory=list)


class GoalKPI(BaseModel):
    name: str
    target: Optional[str] = None
    unit: Optional[str] = None


class AnalyzedGoal(BaseModel):
    request_id: str
    primary_goal: str
    sub_goals: List[str] = Field(default_factory=list)
    success_criteria: List[str] = Field(default_factory=list)
    kpis: List[GoalKPI] = Field(default_factory=list)
    deadline_hint: Optional[str] = None
    audience: Optional[str] = None
    reasoning: List[str] = Field(default_factory=list)


class RiskFactor(BaseModel):
    factor: str
    severity: RiskLevel
    mitigation: Optional[str] = None


class RiskAssessment(BaseModel):
    request_id: str
    overall: RiskLevel
    factors: List[RiskFactor] = Field(default_factory=list)
    score: float = 0.0                    # 0..1 (higher = riskier)


# ─── planning ───────────────────────────────────────────────────────────────
class ExecutionStep(BaseModel):
    order: int
    step_id: str = Field(default_factory=lambda: uuid4().hex)
    brain_id: str
    action: str                           # e.g. "analyze" | "generate" | "review"
    inputs: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[int] = Field(default_factory=list)
    priority: Priority = Priority.P1
    expected_confidence: float = 0.7      # 0..1
    reasoning: List[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    plan_id: str = Field(default_factory=lambda: uuid4().hex)
    request_id: str
    strategy: StrategyId
    steps: List[ExecutionStep] = Field(default_factory=list)
    estimated_total_confidence: float = 0.0
    reasoning: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


# ─── execution & quality ────────────────────────────────────────────────────
class StepResult(BaseModel):
    step_id: str
    order: int
    brain_id: str
    status: StepStatus
    output: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0               # 0..1
    latency_ms: float = 0.0
    attempts: int = 1
    errors: List[str] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)


class QualityIssue(BaseModel):
    step_id: Optional[str] = None
    severity: RiskLevel
    message: str
    hint: Optional[str] = None


class QualityReport(BaseModel):
    overall_score: float = 0.0            # 0..100
    per_step_score: Dict[str, float] = Field(default_factory=dict)  # step_id → score
    issues: List[QualityIssue] = Field(default_factory=list)
    meets_threshold: bool = False
    threshold: float = 70.0


class ApprovalDecision(BaseModel):
    status: ApprovalStatus
    approver: str = "executive"           # "executive" | "human"
    reasons: List[str] = Field(default_factory=list)
    approved_at: Optional[datetime] = None


# ─── timeline / events ──────────────────────────────────────────────────────
class TimelineEvent(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    phase: ExecutiveStatus
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class ExecutiveEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: uuid4().hex)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    kind: str                             # "state.change" | "step.completed" | ...
    payload: Dict[str, Any] = Field(default_factory=dict)


# ─── final result ───────────────────────────────────────────────────────────
class ExecutiveResult(BaseModel):
    run_id: str = Field(default_factory=lambda: uuid4().hex)
    request_id: str
    status: ExecutiveStatus
    output: Dict[str, Any] = Field(default_factory=dict)
    final_message: str = ""
    confidence: float = 0.0               # 0..100
    task: Optional[AnalyzedTask] = None
    goal: Optional[AnalyzedGoal] = None
    risk: Optional[RiskAssessment] = None
    plan: Optional[ExecutionPlan] = None
    steps: List[StepResult] = Field(default_factory=list)
    quality: Optional[QualityReport] = None
    approval: Optional[ApprovalDecision] = None
    attempts: int = 1
    timeline: List[TimelineEvent] = Field(default_factory=list)
    events: List[ExecutiveEvent] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
