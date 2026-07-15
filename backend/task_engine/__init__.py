"""
Universal Task Engine (V2 foundation)

This package is intentionally self-contained. It provides:
  · Contracts   — TaskRequest / TaskExecution / TaskResult / TaskStatus /
                  TaskSummary / TaskTrace / TaskDefinition / TaskContext /
                  ExecutionPlan
  · Lifecycle   — canonical status enum + legal transitions
  · Registry    — central registration of Task Definitions
  · Planner     — request → Execution Plan
  · Executor    — plan → TaskResult (delegates to existing capability layer)
  · Engine      — facade wrapping the above
  · Adapters    — convert existing (V1) pipeline responses to TaskTrace

The engine does NOT own any API route, does NOT own any UI element, and does
NOT change any V1 behaviour. It layers over existing infrastructure so that
future capability types (Image / Design / Video / PDF / Audio Intelligence)
can be added by registering a new TaskDefinition — nothing else.
"""

from .adapters import pipeline_response_to_task_result
from .capabilities import (
    BaseCapability,
    CapabilityFactory,
    CapabilityKind,
    CapabilityMetadata,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityResponse,
    CapabilityStatus,
    HealthCheckResult,
    build_default_mock_registry,
)
from .contracts import (
    ExecutionPlan,
    ExecutionStep,
    TaskCategory,
    TaskContext,
    TaskDefinition,
    TaskExecution,
    TaskExecutionMode,
    TaskInput,
    TaskMetadata,
    TaskOutput,
    TaskPriority,
    TaskRequest,
    TaskResult,
    TaskStatus,
    TaskSummary,
    TaskTrace,
    TaskTraceEvent,
)
from .engine import TaskEngine
from .executor import TaskExecutor
from .integrations import (
    TaskEngineIntegrationBridge,
    execution_plan_to_task_execution_plan,
    process_run_to_task_result,
    task_classification_to_task_request,
)
from .lifecycle import TaskLifecycle
from .planner import TaskPlanner
from .registry import TaskRegistry, default_task_registry

__all__ = [
    # Task-side
    "ExecutionPlan",
    "ExecutionStep",
    "TaskCategory",
    "TaskContext",
    "TaskDefinition",
    "TaskEngine",
    "TaskExecution",
    "TaskExecutionMode",
    "TaskExecutor",
    "TaskInput",
    "TaskLifecycle",
    "TaskMetadata",
    "TaskOutput",
    "TaskPlanner",
    "TaskPriority",
    "TaskRegistry",
    "TaskRequest",
    "TaskResult",
    "TaskStatus",
    "TaskSummary",
    "TaskTrace",
    "TaskTraceEvent",
    "TaskEngineIntegrationBridge",
    "task_classification_to_task_request",
    "execution_plan_to_task_execution_plan",
    "process_run_to_task_result",
    "default_task_registry",
    # Capability-side (Epic 2)
    "BaseCapability",
    "CapabilityFactory",
    "CapabilityKind",
    "CapabilityMetadata",
    "CapabilityRegistry",
    "CapabilityRequest",
    "CapabilityResponse",
    "CapabilityStatus",
    "HealthCheckResult",
    "build_default_mock_registry",
]
