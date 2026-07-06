"""
Task Executor.

Runs a TaskExecution through its lifecycle:
    Created → Validated → Planned → Executing → Completed / Failed / NeedsReview

The executor is capability-agnostic. When a bound `capability_runner` is
supplied it is used to perform the actual work (a thin adapter over V1
services). When absent, the executor still runs the full lifecycle but
produces an empty output — this makes the engine independently testable and
suitable for a future AI Runtime that swaps the runner.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .contracts import (
    ExecutionPlan,
    TaskContext,
    TaskDefinition,
    TaskExecution,
    TaskRequest,
    TaskResult,
    TaskStatus,
    TaskTrace,
)
from .lifecycle import TaskLifecycle
from .planner import TaskPlanner

CapabilityRunner = Callable[[TaskContext, ExecutionPlan], Dict[str, Any]]


class TaskExecutor:
    def __init__(self, planner: TaskPlanner, capability_runner: Optional[CapabilityRunner] = None) -> None:
        self.planner = planner
        self.capability_runner = capability_runner

    # ── main entry ──
    def execute(self, request: TaskRequest, capability_runner: Optional[CapabilityRunner] = None) -> TaskResult:
        runner = capability_runner or self.capability_runner
        # 1. Resolve definition (may raise → convert into failed result).
        try:
            definition = self.planner.resolve(request)
        except ValueError as error:
            return self._error_result(request, str(error))

        context = TaskContext(
            correlation_id=request.correlation_id,
            definition=definition,
            request=request,
        )
        execution = TaskExecution(
            run_id=context.run_id,
            task_id=definition.id,
            trace=TaskTrace(run_id=context.run_id),
        )
        execution.trace.append(TaskStatus.CREATED, "Task created", {"task_id": definition.id})

        # 2. Validate inputs → VALIDATED
        try:
            context.validated_inputs = self._validate_inputs(definition, request.input)
            self._transition(execution, TaskStatus.VALIDATED, "Inputs validated")
        except ValueError as error:
            self._transition(execution, TaskStatus.FAILED, "Validation failed", {"reason": str(error)})
            execution.errors.append({"stage": "validate", "message": str(error)})
            return self._build_result(execution, context, plan=None, output={}, confidence=0.0)

        # 3. Plan → PLANNED
        plan = self.planner.plan(request, definition)
        plan.run_id = execution.run_id  # bind plan to this run
        execution.plan = plan
        context.reasoning.extend(plan.reasoning)
        self._transition(execution, TaskStatus.PLANNED, "Plan built", {"steps": len(plan.steps)})

        # 4. Execute → EXECUTING → terminal
        self._transition(execution, TaskStatus.EXECUTING, "Executing capabilities")
        output: Dict[str, Any] = {}
        executed: List[str] = []
        failed: List[str] = []
        confidence = definition.confidence
        try:
            if runner is not None:
                output = runner(context, plan) or {}
                executed = list(output.get("_executed_capabilities", []) or [step.capability_id for step in plan.steps])
                failed = list(output.get("_failed_capabilities", []))
                if "confidence" in output:
                    confidence = float(output["confidence"])
                for reason in output.get("_reasoning", []) or []:
                    context.reasoning.append(str(reason))
            else:
                # No runner attached — this is by design (V1 executes through
                # its own pipeline). Treat as no-op success with empty output.
                executed = [step.capability_id for step in plan.steps]
            if failed:
                self._transition(execution, TaskStatus.NEEDS_REVIEW, "Some capabilities failed", {"failed": failed})
            elif confidence < 55:
                self._transition(execution, TaskStatus.NEEDS_REVIEW, "Low confidence", {"confidence": confidence})
            else:
                self._transition(execution, TaskStatus.COMPLETED, "Task completed")
        except Exception as error:  # noqa: BLE001 — any runner failure must produce a FAILED result
            execution.errors.append({"stage": "execute", "message": str(error)})
            self._transition(execution, TaskStatus.FAILED, "Execution failed", {"reason": str(error)})

        return self._build_result(execution, context, plan=plan, output=output, confidence=confidence,
                                  executed=executed, failed=failed)

    # ── helpers ──
    def _validate_inputs(self, definition: TaskDefinition, provided: Dict[str, Any]) -> Dict[str, Any]:
        validated: Dict[str, Any] = {}
        for spec in definition.required_inputs:
            if spec.name in provided and provided[spec.name] not in (None, ""):
                validated[spec.name] = provided[spec.name]
            elif spec.required and spec.default is None:
                raise ValueError(f"إدخال إلزامي مفقود: {spec.name}")
            else:
                validated[spec.name] = spec.default
        # pass-through any extra keys (metadata) untouched
        for key, value in provided.items():
            validated.setdefault(key, value)
        return validated

    def _transition(self, execution: TaskExecution, target: TaskStatus, message: str,
                    detail: Optional[Dict[str, Any]] = None) -> None:
        TaskLifecycle.assert_transition(execution.status, target)
        execution.transition(target, message, detail)

    def _build_result(
        self,
        execution: TaskExecution,
        context: TaskContext,
        plan: Optional[ExecutionPlan],
        output: Dict[str, Any],
        confidence: float,
        executed: Optional[List[str]] = None,
        failed: Optional[List[str]] = None,
    ) -> TaskResult:
        # Strip internal control keys before returning to caller.
        clean_output = {k: v for k, v in output.items() if not k.startswith("_")}
        return TaskResult(
            run_id=execution.run_id,
            task_id=execution.task_id,
            status=execution.status,
            output=clean_output,
            confidence=confidence,
            executed_capabilities=executed or [],
            failed_capabilities=failed or [],
            next_actions=list(clean_output.get("next_actions", [])) if isinstance(clean_output.get("next_actions"), list) else [],
            reasoning=list(context.reasoning),
            errors=list(execution.errors),
            trace=execution.trace,
        )

    def _error_result(self, request: TaskRequest, message: str) -> TaskResult:
        trace = TaskTrace(run_id="00000000")
        trace.append(TaskStatus.FAILED, "Unable to resolve Task", {"reason": message})
        return TaskResult(
            run_id="00000000",
            task_id=request.task_id or (request.intent or "unknown"),
            status=TaskStatus.FAILED,
            output={},
            confidence=0.0,
            errors=[{"stage": "resolve", "message": message}],
            trace=trace,
        )
