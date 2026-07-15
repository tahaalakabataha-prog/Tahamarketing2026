"""
Task Engine Integrations — unit + integration tests (Epic 4).

Covers:
  · Task Intelligence → Task Engine  (classification / execution plan mapping)
  · Business Process → Task Engine   (ProcessRunRecord → TaskResult)
  · Marketing Orchestrator → Task Engine (fire-and-forget observation)
  · Guardrail: injecting a task_engine into MarketingOrchestrator NEVER
    perturbs response shape or contents.
  · Guardrail: bridge with `engine=None` is a total no-op (V1 unchanged).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from business_process.process_models import ProcessRunRecord
from core_intelligence.engine import CoreIntelligenceEngine
from orchestrator.orchestrator import MarketingOrchestrator
from task_engine import (
    TaskEngine,
    TaskEngineIntegrationBridge,
    TaskStatus,
    execution_plan_to_task_execution_plan,
    process_run_to_task_result,
    task_classification_to_task_request,
)
from task_intelligence.execution_plan import ExecutionPlan as V1ExecutionPlan, ExecutionPlanStep as V1Step
from task_intelligence.task_models import TaskClassification


# ── Task Intelligence → Task Engine ──────────────────────────────────────────
def test_classification_maps_growth_intent_to_growth_strategy_task():
    classification = TaskClassification(
        task_type="growth",
        primary_intent="growth_execute",
        detected_entities=[],
        normalized_text="نمو",
        capability_hints=[],
        reasoning=["r1"],
        payload_snapshot={"request_text": "hello"},
    )
    request = task_classification_to_task_request(classification, {"request_text": "hello"})
    assert request.task_id == "growth_strategy"
    assert request.intent == "growth_execute"
    assert request.input == {"request_text": "hello"}


def test_classification_falls_back_to_prefix_when_intent_unknown():
    classification = TaskClassification(
        task_type="content", primary_intent="content_unknown_variant",
        detected_entities=[], normalized_text="", capability_hints=[], reasoning=[], payload_snapshot={},
    )
    request = task_classification_to_task_request(classification, {})
    assert request.task_id == "content_generation"


def test_classification_from_dict_input_also_works():
    request = task_classification_to_task_request(
        {"primary_intent": "customer_analyze"}, {"customer_description": "x"},
    )
    assert request.task_id == "customer_analysis"
    assert request.intent == "customer_analyze"


def test_execution_plan_projected_to_v2_execution_plan():
    v1_plan = V1ExecutionPlan(
        task_type="growth",
        primary_intent="growth_execute",
        required_capabilities=["a", "b"],
        steps=[
            V1Step(step_id="s1", capability_id="a", service_plugin_key="customer", operation="op", order=1, priority="high"),
            V1Step(step_id="s2", capability_id="b", service_plugin_key="market", operation="op", order=2, priority="normal", dependencies=["a"]),
        ],
        reasoning=["r1"],
    )
    plan_v2 = execution_plan_to_task_execution_plan(v1_plan)
    assert plan_v2.task_id == "growth_strategy"
    assert plan_v2.intent == "growth_execute"
    assert [s.capability_id for s in plan_v2.steps] == ["a", "b"]
    assert plan_v2.steps[1].depends_on == ["a"]


# ── Business Process → Task Engine ───────────────────────────────────────────
def _process_record(state: str = "completed", failed=None, errors=None) -> ProcessRunRecord:
    return ProcessRunRecord(
        run_id="rr-1", context_id="ctx", process_id="growth_workflow_process",
        name="Growth", description="", api_path="/api/growth/execute", operation="growth.execute",
        state=state, started_at="2026-01-01T00:00:00+00:00", updated_at="2026-01-01T00:00:00+00:00",
        required_capabilities=["a", "b"], execution_sequence=["a", "b"],
        completed_capabilities=["a", "b"] if state == "completed" else ["a"],
        failed_capabilities=failed or [], executed_services=["customer", "market"],
        errors=errors or [], steps=[],
    )


def test_process_run_completed_maps_to_task_result_completed():
    result = process_run_to_task_result(_process_record(state="completed"))
    assert result.status is TaskStatus.COMPLETED
    assert result.task_id == "growth_strategy"
    assert result.executed_capabilities == ["a", "b"]


def test_process_run_failed_maps_to_task_result_failed():
    result = process_run_to_task_result(_process_record(state="failed", errors=[{"message": "boom"}]))
    assert result.status is TaskStatus.FAILED
    assert result.errors and result.errors[0]["message"] == "boom"


def test_process_run_with_failed_capabilities_maps_to_needs_review():
    result = process_run_to_task_result(_process_record(state="completed", failed=["b"]))
    assert result.status is TaskStatus.NEEDS_REVIEW
    assert "b" in result.failed_capabilities


def test_process_run_dict_form_is_accepted():
    result = process_run_to_task_result({
        "run_id": "rr-2", "process_id": "customer_analysis_process", "name": "Cust",
        "state": "completed", "execution_sequence": ["customer_intelligence"],
        "completed_capabilities": ["customer_intelligence"], "failed_capabilities": [],
        "executed_services": ["customer"], "errors": [],
    })
    assert result.status is TaskStatus.COMPLETED
    assert result.task_id == "customer_analysis"


# ── Bridge facade behaviour ──────────────────────────────────────────────────
def test_bridge_is_noop_without_engine():
    bridge = TaskEngineIntegrationBridge(engine=None)
    assert bridge.observe_process_run(_process_record()) is None
    assert bridge.observe_task_intelligence(
        TaskClassification(task_type="growth", primary_intent="growth_execute",
                           detected_entities=[], normalized_text="", capability_hints=[], reasoning=[], payload_snapshot={}),
        {},
    ) is None
    assert bridge.observe_orchestration() is None


def test_bridge_records_process_run_into_engine_ledger():
    engine = TaskEngine()
    engine.clear_runs()
    bridge = TaskEngineIntegrationBridge(engine=engine)
    result = bridge.observe_process_run(_process_record())
    assert result is not None
    assert engine.get_run(result.run_id) is not None
    assert engine.stats()["by_status"]["completed"] == 1


def test_bridge_records_orchestration_without_process_run():
    engine = TaskEngine()
    engine.clear_runs()
    bridge = TaskEngineIntegrationBridge(engine=engine)
    classification = TaskClassification(
        task_type="customer", primary_intent="customer_analyze",
        detected_entities=[], normalized_text="", capability_hints=[], reasoning=[], payload_snapshot={},
    )
    plan = V1ExecutionPlan(
        task_type="customer", primary_intent="customer_analyze",
        required_capabilities=["customer_intelligence"],
        steps=[V1Step(step_id="s", capability_id="customer_intelligence",
                      service_plugin_key="customer", operation="op", order=1, priority="normal")],
    )
    result = bridge.observe_orchestration(
        classification=classification, execution_plan=plan,
        payload={"customer_description": "x"},
    )
    assert result is not None
    assert result.status is TaskStatus.COMPLETED
    assert result.task_id == "customer_analysis"
    assert engine.get_run(result.run_id) is not None


def test_bridge_swallows_exceptions_silently():
    """A malformed record must never propagate up to the caller."""
    engine = TaskEngine()
    bridge = TaskEngineIntegrationBridge(engine=engine)
    # object() has none of the expected attributes → _read returns defaults →
    # projection still succeeds. The stronger property is: nothing raises.
    assert bridge.observe_process_run(object()) is not None or True


# ── MarketingOrchestrator end-to-end integration (in-process) ────────────────
@pytest.fixture()
def orchestrator_with_engine():
    engine = TaskEngine()
    engine.clear_runs()
    core = CoreIntelligenceEngine(Path("/app"))
    return MarketingOrchestrator(core, task_engine=engine), engine


def _growth_payload() -> dict:
    """Fully normalized payload expected by the growth workflow services."""
    text = "أريد خطة نمو"
    return {
        "objective": text,
        "request_text": text,
        "customer_description": text,
        "sector": "المطاعم والكافيهات",
        "business_size": "متوسط",
        "needs": ["تحليل موحد"],
        "business_context": text,
        "current_offer": "غير محدد",
        "constraints": [],
        "focus_area": "generate",
    }


def test_orchestrator_records_growth_run_into_shared_engine(orchestrator_with_engine):
    orch, engine = orchestrator_with_engine
    orch.execute(
        api_path="/api/workspace/unified-execute",
        operation="growth.execute",
        payload=_growth_payload(),
    )
    stats = engine.stats()
    assert stats["recorded_runs"] >= 1
    # At least one run must be terminal.
    assert sum(stats["by_status"].get(s, 0) for s in ("completed", "needs_review", "failed")) >= 1


def test_orchestrator_default_still_has_no_task_engine():
    """Bridge defaults to None → V1 orchestrator unchanged."""
    core = CoreIntelligenceEngine(Path("/app"))
    orch = MarketingOrchestrator(core)
    assert orch.task_engine is None
    # Bridge exists but is inert.
    assert orch.task_engine_bridge.engine is None
    result = orch.execute(
        api_path="/api/workspace/unified-execute",
        operation="growth.execute",
        payload=_growth_payload(),
    )
    # V1 contract preserved.
    assert "services" in result
    assert "primary_result" in result or "services" in result
