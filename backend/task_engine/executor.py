"""
Task Executor.

Runs a TaskExecution through its lifecycle:
    Created → Validated → Planned → Executing → Completed / Failed / NeedsReview

The executor is capability-agnostic. It accepts (in priority order):
    1. An explicit `capability_runner` callable (Epic 1 style)  — highest priority
    2. A bound `capability_registry` (Epic 2)                    — used per-step
    3. Neither → still runs the full lifecycle producing an empty output

This ordering guarantees Epic 1 code paths continue to work bit-for-bit
while Epic 2 gains a first-class dependency-injection path.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .capabilities.contracts import (
    CapabilityRequest as _CapReq,
    CapabilityStatus as _CapStatus,
)
from .capabilities.registry import CapabilityRegistry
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
    def __init__(
        self,
        planner: TaskPlanner,
        capability_runner: Optional[CapabilityRunner] = None,
        capability_registry: Optional[CapabilityRegistry] = None,
    ) -> None:
        self.planner = planner
        self.capability_runner = capability_runner
        self.capability_registry = capability_registry

    # ── main entry ──
    def execute(
        self,
        request: TaskRequest,
        capability_runner: Optional[CapabilityRunner] = None,
        capability_registry: Optional[CapabilityRegistry] = None,
    ) -> TaskResult:
        runner = capability_runner or self.capability_runner
        registry = capability_registry or self.capability_registry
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
                # Epic 1 path — untouched.
                output = runner(context, plan) or {}
                executed = list(output.get("_executed_capabilities", []) or [step.capability_id for step in plan.steps])
                failed = list(output.get("_failed_capabilities", []))
                if "confidence" in output:
                    confidence = float(output["confidence"])
                for reason in output.get("_reasoning", []) or []:
                    context.reasoning.append(str(reason))
            elif registry is not None:
                # Epic 2 path — per-step capability resolution + execution.
                output, executed, failed, confidence = self._execute_via_registry(
                    context, plan, registry, definition
                )
            else:
                # No runner / registry — logically executed, empty output.
                executed = [step.capability_id for step in plan.steps]

            if failed:
                self._transition(execution, TaskStatus.NEEDS_REVIEW, "Some capabilities failed", {"failed": failed})
            elif confidence < 55:
                self._transition(execution, TaskStatus.NEEDS_REVIEW, "Low confidence", {"confidence": confidence})
            else:
                self._transition(execution, TaskStatus.COMPLETED, "Task completed")
        except Exception as error:  # noqa: BLE001 — any runner/registry failure produces FAILED
            execution.errors.append({"stage": "execute", "message": str(error)})
            self._transition(execution, TaskStatus.FAILED, "Execution failed", {"reason": str(error)})

        return self._build_result(execution, context, plan=plan, output=output, confidence=confidence,
                                  executed=executed, failed=failed)

    # ── Epic 2: per-step execution via registry ──
    def _execute_via_registry(
        self,
        context: TaskContext,
        plan: ExecutionPlan,
        registry: CapabilityRegistry,
        definition: TaskDefinition,
    ) -> tuple[Dict[str, Any], List[str], List[str], float]:
        """
        For each planned step, resolve a capability from the registry and
        invoke it. Aggregates outputs into a single dict keyed by
        capability_id, tracks executed / failed, and averages confidence.
        """
        aggregate: Dict[str, Any] = {}
        executed: List[str] = []
        failed: List[str] = []
        confidences: List[float] = []

        for step in plan.steps:
            capability = registry.get(step.capability_id) or registry.resolve_first(
                task_id=definition.id, capability_id=None
            )
            if capability is None:
                failed.append(step.capability_id)
                context.reasoning.append(f"القدرة '{step.capability_id}' غير مسجلة")
                continue
            if capability.status != _CapStatus.AVAILABLE:
                failed.append(capability.id)
                context.reasoning.append(f"القدرة '{capability.id}' غير متاحة ({capability.status.value})")
                continue
            cap_request = _CapReq(
                capability_id=capability.id,
                task_id=definition.id,
                kind=capability.kind,
                payload={**context.validated_inputs, **context.request.input, "task_id": definition.id},
                mode=context.request.execution_mode.value,
                correlation_id=context.correlation_id,
            )
            response = capability.execute(cap_request)
            if response.status == _CapStatus.AVAILABLE and response.error is None:
                executed.append(capability.id)
                confidences.append(response.confidence or definition.confidence)
                aggregate[capability.id] = response.output
            else:
                failed.append(capability.id)
                context.reasoning.append(
                    f"القدرة '{capability.id}' انتهت بحالة {response.status.value}: {response.error or ''}"
                )

        confidence = sum(confidences) / len(confidences) if confidences else definition.confidence
        # Provide a canonical view alongside per-capability outputs.
        aggregate.setdefault("capability_outputs", dict(aggregate))
        return aggregate, executed, failed, float(confidence)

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
