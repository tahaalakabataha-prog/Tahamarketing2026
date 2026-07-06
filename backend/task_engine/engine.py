"""
Task Engine facade.

Single entry point that composes Registry + Planner + Executor and keeps an
in-memory ledger of runs. This layer is what future runtimes (AI Runtime,
CLI, SDK) will consume — never the individual components directly.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional

from .adapters import pipeline_response_to_task_result
from .capabilities.registry import CapabilityRegistry
from .contracts import (
    ExecutionPlan,
    TaskCategory,
    TaskDefinition,
    TaskRequest,
    TaskResult,
    TaskStatus,
    TaskSummary,
)
from .executor import CapabilityRunner, TaskExecutor
from .planner import TaskPlanner
from .registry import TaskRegistry, default_task_registry


class TaskEngine:
    def __init__(
        self,
        registry: Optional[TaskRegistry] = None,
        planner: Optional[TaskPlanner] = None,
        executor: Optional[TaskExecutor] = None,
        capability_runner: Optional[CapabilityRunner] = None,
        capability_registry: Optional[CapabilityRegistry] = None,
    ) -> None:
        self.registry = registry or default_task_registry
        self.planner = planner or TaskPlanner(self.registry)
        self.executor = executor or TaskExecutor(
            self.planner,
            capability_runner=capability_runner,
            capability_registry=capability_registry,
        )
        self.capability_registry = capability_registry
        self._runs: Dict[str, TaskResult] = {}

    # ── registry surface ──
    def register(self, definition: TaskDefinition) -> TaskDefinition:
        return self.registry.register(definition)

    def list_definitions(self) -> List[TaskDefinition]:
        return self.registry.list()

    def get_definition(self, task_id: str) -> Optional[TaskDefinition]:
        return self.registry.get(task_id)

    # ── planning ──
    def plan(self, request: TaskRequest) -> ExecutionPlan:
        return self.planner.plan(request)

    # ── execution ──
    def execute(
        self,
        request: TaskRequest,
        runner: Optional[CapabilityRunner] = None,
        capability_registry: Optional[CapabilityRegistry] = None,
    ) -> TaskResult:
        result = self.executor.execute(
            request,
            capability_runner=runner,
            capability_registry=capability_registry or self.capability_registry,
        )
        self._runs[result.run_id] = result
        return result

    # ── observation of V1 pipeline runs ──
    def observe(self, pipeline_response, *, task_id: str = "growth_strategy") -> TaskResult:
        """
        Store a V1 UnifiedWorkspaceResponse as a Task ledger entry.
        Never mutates the pipeline response — used purely for tracing so that
        the future AI Runtime can see every V1 execution as a Task.
        """
        result = pipeline_response_to_task_result(pipeline_response, task_id=task_id)
        self._runs[result.run_id] = result
        return result

    # ── ledger ──
    def get_run(self, run_id: str) -> Optional[TaskResult]:
        return self._runs.get(run_id)

    def list_runs(self) -> List[TaskSummary]:
        summaries: List[TaskSummary] = []
        for result in self._runs.values():
            definition = self.registry.get(result.task_id)
            summaries.append(TaskSummary(
                run_id=result.run_id,
                task_id=result.task_id,
                status=result.status,
                started_at=result.trace.events[0].at if result.trace.events else __import__("datetime").datetime.now(),
                completed_at=result.trace.events[-1].at if result.trace.events and result.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.NEEDS_REVIEW) else None,
                confidence=result.confidence,
                intent=definition.intent if definition else "",
                category=definition.category if definition else TaskCategory.GENERIC,
            ))
        return summaries

    def clear_runs(self) -> None:
        self._runs.clear()

    # ── introspection ──
    def stats(self) -> dict:
        by_status: Dict[str, int] = {}
        for result in self._runs.values():
            by_status[result.status.value] = by_status.get(result.status.value, 0) + 1
        return {
            "registered_tasks": len(self.registry.list()),
            "recorded_runs": len(self._runs),
            "by_status": by_status,
        }
