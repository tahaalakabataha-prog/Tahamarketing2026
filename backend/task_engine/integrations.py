"""
Task Engine Integrations Bridge (V2 Foundation · Epic 4)

Non-invasive integration seam between the Universal Task Engine and the three
remaining V1 subsystems it needs to see-through without owning them:

    · MarketingOrchestrator   → observes every orchestration end-to-end
    · Business Process Engine → observes every ProcessRunRecord
    · Task Intelligence       → V1 classifications / plans → V2 TaskRequest / ExecutionPlan

Everything here is a projection or a wrapper. No V1 module is modified.
None of these bridges call V1 APIs. They only transform DTOs and record the
resulting TaskResult inside the shared TaskEngine ledger — exactly the same
role played today by `UnifiedRequestPipeline.observe(...)`.

If TaskEngine is not passed in, all bridges are inert no-ops. This preserves
V1 behaviour bit-for-bit when V2 kernel is not wired.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import uuid4

from .contracts import (
    ExecutionPlan as V2ExecutionPlan,
    ExecutionStep as V2ExecutionStep,
    TaskRequest,
    TaskResult,
    TaskStatus,
    TaskTrace,
)
from .engine import TaskEngine


# ── Task Intelligence ↔ Task Engine ──────────────────────────────────────────
_INTENT_TO_TASK_ID: Dict[str, str] = {
    "customer_analyze": "customer_analysis",
    "market_analyze": "market_analysis",
    "recommendation_generate": "recommendation_generation",
    "growth_execute": "growth_strategy",
    "sales_intelligence": "sales_analysis",
    "campaign_intelligence": "campaign_analysis",
    "content_intelligence": "content_generation",
}


def _task_id_for_intent(intent: str) -> Optional[str]:
    """Return the canonical Task Engine task_id for a V1 primary_intent."""
    if not intent:
        return None
    # 1. Explicit mapping
    if intent in _INTENT_TO_TASK_ID:
        return _INTENT_TO_TASK_ID[intent]
    # 2. Prefix-based fallback (task_intelligence emits "customer_*", "market_*", ...)
    for prefix, task_id in (
        ("growth", "growth_strategy"),
        ("customer", "customer_analysis"),
        ("market", "market_analysis"),
        ("recommendation", "recommendation_generation"),
        ("sales", "sales_analysis"),
        ("campaign", "campaign_analysis"),
        ("content", "content_generation"),
    ):
        if intent.startswith(prefix):
            return task_id
    return None


def task_classification_to_task_request(
    classification: Any,
    payload: Dict[str, Any],
    *,
    correlation_id: Optional[str] = None,
) -> TaskRequest:
    """
    V1 TaskClassification → V2 TaskRequest.

    Accepts anything with `primary_intent` (Pydantic model, dict, dataclass).
    Uses `task_id` mapping when available; otherwise leaves both empty so the
    planner falls back to its heuristic.
    """
    intent = _read(classification, "primary_intent") or ""
    task_id = _task_id_for_intent(intent)
    return TaskRequest(
        task_id=task_id,
        intent=intent or None,
        input=dict(payload or {}),
        correlation_id=correlation_id,
    )


def execution_plan_to_task_execution_plan(
    v1_plan: Any,
    *,
    run_id: Optional[str] = None,
) -> V2ExecutionPlan:
    """V1 ExecutionPlan → V2 ExecutionPlan (contract-only projection)."""
    steps_v1 = list(_read(v1_plan, "steps", []) or [])
    reasoning = list(_read(v1_plan, "reasoning", []) or [])
    intent = _read(v1_plan, "primary_intent") or ""
    task_id = _task_id_for_intent(intent) or "growth_strategy"
    steps_v2: List[V2ExecutionStep] = []
    for step in steps_v1:
        capability_id = _read(step, "capability_id") or _read(step, "step_id") or ""
        order = int(_read(step, "order", len(steps_v2) + 1) or (len(steps_v2) + 1))
        deps = list(_read(step, "dependencies", []) or [])
        steps_v2.append(V2ExecutionStep(
            order=order, capability_id=str(capability_id),
            description=f"projected:{capability_id}", depends_on=[str(d) for d in deps],
        ))
    return V2ExecutionPlan(
        run_id=run_id or uuid4().hex,
        task_id=task_id,
        intent=intent,
        steps=steps_v2,
        reasoning=reasoning,
        estimated_confidence=0.0,
    )


# ── Business Process ↔ Task Engine ───────────────────────────────────────────
_PROCESS_TO_TASK_ID: Dict[str, str] = {
    "customer_analysis_process": "customer_analysis",
    "market_analysis_process": "market_analysis",
    "recommendation_process": "recommendation_generation",
    "recommendation_services_process": "recommendation_generation",
    "recommendation_campaign_process": "recommendation_generation",
    "recommendation_pricing_process": "recommendation_generation",
    "recommendation_next_actions_process": "recommendation_generation",
    "growth_workflow_process": "growth_strategy",
}


def _task_id_for_process(process_id: str) -> str:
    return _PROCESS_TO_TASK_ID.get(process_id or "", "growth_strategy")


def _state_to_status(state: str, failed_capabilities: List[str], errors: List[Any]) -> TaskStatus:
    if errors:
        return TaskStatus.FAILED
    if state == "failed":
        return TaskStatus.FAILED
    if failed_capabilities:
        return TaskStatus.NEEDS_REVIEW
    if state == "completed":
        return TaskStatus.COMPLETED
    return TaskStatus.NEEDS_REVIEW


def process_run_to_task_result(record: Any) -> TaskResult:
    """
    V1 ProcessRunRecord (or equivalent dict) → V2 TaskResult.

    Used by the BusinessProcessBridge when a process finalises. Never mutates
    the record and never talks to the repository.
    """
    process_id = str(_read(record, "process_id") or "")
    task_id = _task_id_for_process(process_id)
    completed = list(_read(record, "completed_capabilities", []) or [])
    failed = list(_read(record, "failed_capabilities", []) or [])
    executed_services = list(_read(record, "executed_services", []) or [])
    errors_raw = list(_read(record, "errors", []) or [])
    state = str(_read(record, "state") or "")
    run_id = str(_read(record, "run_id") or uuid4().hex)
    status = _state_to_status(state, failed, errors_raw)

    trace = TaskTrace(run_id=run_id)
    trace.append(TaskStatus.CREATED, "bp:created", {"process_id": process_id})
    trace.append(TaskStatus.VALIDATED, "bp:validated", {})
    trace.append(TaskStatus.PLANNED, "bp:planned", {"sequence": list(_read(record, "execution_sequence", []) or [])})
    trace.append(TaskStatus.EXECUTING, "bp:executing", {"executed_services": executed_services})
    trace.append(status, f"bp:{status.value}", {"failed_capabilities": failed})

    errors: List[Dict[str, Any]] = []
    for item in errors_raw:
        errors.append(item if isinstance(item, dict) else {"message": str(item)})

    return TaskResult(
        run_id=run_id,
        task_id=task_id,
        status=status,
        output={
            "process_id": process_id,
            "process_name": _read(record, "name") or "",
            "execution_sequence": list(_read(record, "execution_sequence", []) or []),
            "completed_capabilities": completed,
        },
        confidence=0.0,  # BP layer does not expose a confidence score
        executed_capabilities=completed or executed_services,
        failed_capabilities=failed,
        next_actions=[],
        reasoning=[f"process={process_id}", f"state={state}"],
        errors=errors,
        trace=trace,
    )


# ── Facade the orchestrator plugs in ─────────────────────────────────────────
class TaskEngineIntegrationBridge:
    """
    Optional facade wired into MarketingOrchestrator / ProcessExecutor.

    Nothing here is called at import time. Every method is guarded so that a
    None engine short-circuits into a no-op — that is the guarantee that V1
    behaviour is untouched when the bridge is not installed.
    """

    def __init__(self, engine: Optional[TaskEngine] = None) -> None:
        self.engine = engine

    # Task Intelligence integration
    def observe_task_intelligence(
        self,
        classification: Any,
        payload: Dict[str, Any],
        *,
        correlation_id: Optional[str] = None,
    ) -> Optional[TaskRequest]:
        """
        Fold a V1 TaskClassification into the shared engine as an addressable
        TaskRequest. Never executes anything.
        """
        if self.engine is None or classification is None:
            return None
        try:
            return task_classification_to_task_request(
                classification, payload, correlation_id=correlation_id,
            )
        except Exception:  # noqa: BLE001 — defensive by contract
            return None

    # Business Process integration
    def observe_process_run(self, record: Any) -> Optional[TaskResult]:
        """
        Record a V1 ProcessRunRecord as a TaskResult in the engine ledger.
        Fire-and-forget — any error is swallowed.
        """
        if self.engine is None or record is None:
            return None
        try:
            result = process_run_to_task_result(record)
            self.engine._runs[result.run_id] = result  # noqa: SLF001 — package-internal
            return result
        except Exception:  # noqa: BLE001 — defensive by contract
            return None

    # Marketing Orchestrator integration
    def observe_orchestration(
        self,
        *,
        classification: Any = None,
        execution_plan: Any = None,
        process_run: Any = None,
        payload: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
    ) -> Optional[TaskResult]:
        """
        Combined hook used by MarketingOrchestrator at end of `execute()`.
        Records a single TaskResult in the engine ledger and returns it (or
        None when there is nothing usable). Never raises.
        """
        if self.engine is None:
            return None
        try:
            # A process run gives us the most accurate picture.
            if process_run is not None:
                return self.observe_process_run(process_run)
            # Otherwise, fabricate a minimal TaskResult from classification + plan.
            request = self.observe_task_intelligence(
                classification, payload or {}, correlation_id=correlation_id,
            )
            if request is None:
                return None
            plan = execution_plan_to_task_execution_plan(execution_plan) if execution_plan is not None else None
            run_id = plan.run_id if plan is not None else uuid4().hex
            trace = TaskTrace(run_id=run_id)
            trace.append(TaskStatus.CREATED, "orch:created", {})
            trace.append(TaskStatus.VALIDATED, "orch:validated", {})
            trace.append(TaskStatus.PLANNED, "orch:planned", {"steps": len(plan.steps) if plan else 0})
            trace.append(TaskStatus.EXECUTING, "orch:executing", {})
            trace.append(TaskStatus.COMPLETED, "orch:completed", {})
            result = TaskResult(
                run_id=run_id,
                task_id=(plan.task_id if plan is not None else (request.task_id or "growth_strategy")),
                status=TaskStatus.COMPLETED,
                output={"execution_plan": plan.model_dump() if plan is not None else {}},
                confidence=0.0,
                executed_capabilities=[s.capability_id for s in (plan.steps if plan is not None else [])],
                failed_capabilities=[],
                next_actions=[],
                reasoning=list(plan.reasoning if plan is not None else []),
                errors=[],
                trace=trace,
            )
            self.engine._runs[result.run_id] = result  # noqa: SLF001
            return result
        except Exception:  # noqa: BLE001 — defensive by contract
            return None


# ── Tiny helper — handles dicts / Pydantic / dataclass-like objects ─────────
def _read(source: Any, key: str, default: Any = None) -> Any:
    if source is None:
        return default
    if hasattr(source, "model_dump"):
        try:
            data = source.model_dump()
            return data.get(key, default)
        except Exception:  # noqa: BLE001
            pass
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)
