"""
Executive Orchestrator — real multi-brain collaboration.

Turns the `executive_brain` into an actual orchestrator on top of
the framework's existing `CollaborationEngine`. Given a complex task,
the orchestrator:

  1. analyses the objective (using Executive's existing analyzers),
  2. selects which brains should participate,
  3. groups them into parallel waves (based on declared dependencies),
  4. runs each wave through `BrainManager.collaborate(parallel=True)`,
  5. deduplicates & merges sources,
  6. detects conflicts and per-brain confidences,
  7. synthesises a single Executive Report via AI Runtime,
  8. returns a full timeline + selection log + final confidence.

Nothing here re-implements orchestration logic — every brain call is
delegated to the framework runtime through `CollaborationEngine`.
"""
from __future__ import annotations

from .contracts import (
    BrainSelection,
    ExecutionWave,
    OrchestrationReport,
    OrchestrationRequest,
    TimelineEvent,
    WaveResult,
)
from .dependency_planner import DEFAULT_DEPENDENCIES, DependencyPlanner
from .orchestrator import ExecutiveOrchestrator, default_orchestrator
from .selector import BrainSelector, SelectorConfig
from .synthesizer import ReportSynthesizer

__all__ = [
    "BrainSelection",
    "BrainSelector",
    "DEFAULT_DEPENDENCIES",
    "DependencyPlanner",
    "ExecutionWave",
    "ExecutiveOrchestrator",
    "OrchestrationReport",
    "OrchestrationRequest",
    "ReportSynthesizer",
    "SelectorConfig",
    "TimelineEvent",
    "WaveResult",
    "default_orchestrator",
]
