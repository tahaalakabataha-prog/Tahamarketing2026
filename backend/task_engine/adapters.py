"""
Adapters between the V1 world (UnifiedWorkspaceResponse, service_results,
process runs) and the V2 Task Engine contracts.

These adapters are the ONLY code that touches V1 payloads. They are pure
projections — they never mutate V1 objects and never call any V1 endpoint.
"""
from __future__ import annotations

from typing import Any, List
from uuid import uuid4

from .contracts import (
    ExecutionPlan,
    ExecutionStep,
    TaskResult,
    TaskStatus,
    TaskTrace,
)


def _lookup(response: Any, key: str, default: Any = None) -> Any:
    """Handles both dict-like and Pydantic-model responses."""
    if hasattr(response, "model_dump"):
        response = response.model_dump()
    if isinstance(response, dict):
        return response.get(key, default)
    return getattr(response, key, default)


def pipeline_response_to_task_result(response: Any, *, task_id: str = "growth_strategy") -> TaskResult:
    """
    Project a V1 UnifiedWorkspaceResponse (or equivalent dict) into a V2
    TaskResult. Used by TaskEngine.observe() to build a task trace from any
    V1 pipeline execution without changing the pipeline itself.
    """
    pipeline = _lookup(response, "pipeline", {}) or {}
    business_process = _lookup(response, "business_process") or {}
    executed_processes = _lookup(response, "executed_processes", []) or []
    errors = _lookup(response, "errors", []) or []
    analysis = _lookup(response, "analysis", {}) or {}
    recommendations = _lookup(response, "recommendations", {}) or {}
    next_steps = _lookup(response, "next_steps", []) or []

    executed_services: List[str] = list(pipeline.get("executed_services", []) or [])
    executed_capabilities: List[str] = []
    for process in executed_processes:
        executed_capabilities.extend(process.get("completed_capabilities", []) or [])
    failed_capabilities: List[str] = list((business_process or {}).get("failed_capabilities", []) or [])

    confidence_raw = analysis.get("confidence") or recommendations.get("confidence") or 0
    try:
        confidence = float(confidence_raw)
    except (TypeError, ValueError):
        confidence = 0.0

    # Determine terminal status.
    if errors:
        status = TaskStatus.FAILED
    elif failed_capabilities:
        status = TaskStatus.NEEDS_REVIEW
    elif confidence < 55:
        status = TaskStatus.NEEDS_REVIEW
    else:
        status = TaskStatus.COMPLETED

    run_id = str((business_process or {}).get("run_id") or uuid4().hex)

    trace = TaskTrace(run_id=run_id)
    trace.append(TaskStatus.CREATED, "observed:created", {})
    trace.append(TaskStatus.VALIDATED, "observed:validated", {})
    trace.append(TaskStatus.PLANNED, "observed:planned", {})
    trace.append(TaskStatus.EXECUTING, "observed:executing", {})
    trace.append(status, f"observed:{status.value}", {})

    plan = ExecutionPlan(
        run_id=run_id,
        task_id=task_id,
        intent=str(pipeline.get("primary_intent") or pipeline.get("task_type") or ""),
        steps=[
            ExecutionStep(order=index + 1, capability_id=cap, description=f"observed:{cap}", depends_on=[])
            for index, cap in enumerate(executed_capabilities or executed_services)
        ],
        reasoning=list(pipeline.get("reasoning", []) or []),
        estimated_confidence=confidence,
    )

    return TaskResult(
        run_id=run_id,
        task_id=task_id,
        status=status,
        output={
            "analysis": analysis,
            "recommendations": recommendations,
            "growth_plan": _lookup(response, "growth_plan", {}),
            "next_steps": next_steps,
            "plan": plan.model_dump(),
        },
        confidence=confidence,
        executed_capabilities=executed_capabilities or executed_services,
        failed_capabilities=failed_capabilities,
        next_actions=list(next_steps),
        reasoning=list(pipeline.get("reasoning", []) or []),
        errors=[e if isinstance(e, dict) else {"message": str(e)} for e in errors],
        trace=trace,
    )
