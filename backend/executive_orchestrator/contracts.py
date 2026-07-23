"""
Executive Orchestrator — public contracts.

Every artefact the orchestrator produces is a Pydantic model so it
serialises cleanly through FastAPI and can be persisted or replayed
without loss.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from brain_framework.contracts import ParticipantResult


class OrchestrationRequest(BaseModel):
    """Incoming task from the caller."""
    model_config = ConfigDict(populate_by_name=True)

    request_id: str = Field(default_factory=lambda: uuid4().hex)
    objective: str
    action: str = "analyze"
    context: Dict[str, Any] = Field(default_factory=dict)
    inputs: Dict[str, Any] = Field(default_factory=dict)
    # ── explicit overrides (optional) ──
    include_brains: List[str] = Field(default_factory=list)   # force-include
    exclude_brains: List[str] = Field(default_factory=list)   # force-exclude
    max_brains: int = 5                                        # ceiling for auto-select
    force_sequential: bool = False                             # bypass parallel execution
    require_synthesis: bool = True                             # whether to call AI Runtime for final narrative
    correlation_id: Optional[str] = None


class TimelineEvent(BaseModel):
    """A single timeline entry describing what happened when."""
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    kind: str                                    # analysis|selection|wave_start|wave_end|synthesis|done|error
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class BrainSelection(BaseModel):
    """A record of why a specific brain was selected (or rejected)."""
    brain_id: str
    included: bool
    score: float                                  # relevance score in [0,1]
    reasons: List[str] = Field(default_factory=list)
    depends_on: List[str] = Field(default_factory=list)


class WaveResult(BaseModel):
    """Result of a single collaboration wave."""
    wave_index: int
    brain_ids: List[str]
    parallel: bool
    strategy: str
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    participants: List[ParticipantResult] = Field(default_factory=list)
    winner_brain_id: Optional[str] = None
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)


class ExecutionWave(BaseModel):
    """The plan for a single wave — produced by DependencyPlanner."""
    index: int
    brain_ids: List[str]
    parallel: bool
    reasons: List[str] = Field(default_factory=list)


class OrchestrationReport(BaseModel):
    """The final artefact returned to the caller."""
    request_id: str
    objective: str
    action: str
    # ── analysis ──
    task_category: str
    task_intent: str
    required_capabilities: List[str] = Field(default_factory=list)
    risk_level: str = "low"
    # ── selection ──
    selections: List[BrainSelection] = Field(default_factory=list)
    selected_brains: List[str] = Field(default_factory=list)
    # ── execution ──
    waves: List[ExecutionWave] = Field(default_factory=list)
    wave_results: List[WaveResult] = Field(default_factory=list)
    per_brain_confidence: Dict[str, float] = Field(default_factory=dict)
    per_brain_status: Dict[str, str] = Field(default_factory=dict)
    per_brain_latency_ms: Dict[str, float] = Field(default_factory=dict)
    per_brain_sources: Dict[str, List[Dict[str, Any]]] = Field(default_factory=dict)
    # ── synthesis ──
    executive_summary: str = ""
    merged_output: Dict[str, Any] = Field(default_factory=dict)
    unified_sources: List[Dict[str, Any]] = Field(default_factory=list)
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    final_confidence: float = 0.0
    synthesis_used_ai: bool = False
    synthesis_provider: Optional[str] = None
    synthesis_model: Optional[str] = None
    # ── observability ──
    timeline: List[TimelineEvent] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: Optional[datetime] = None
    duration_ms: float = 0.0
    errors: List[str] = Field(default_factory=list)
