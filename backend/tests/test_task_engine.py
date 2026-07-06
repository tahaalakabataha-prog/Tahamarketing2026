"""
Task Engine — unit-level tests (no HTTP, no server dependency).

Covers:
  · Registration + resolution by id / intent / heuristic
  · Planning (single-task & multi-capability)
  · Lifecycle transitions (legal + illegal)
  · Execution contracts round-trip
  · Adapter: V1 UnifiedWorkspaceResponse → TaskResult
  · Integration seam: Unified pipeline observation (module-level only)

These tests never call any HTTP endpoint. They exercise the engine
in-process to guarantee the abstraction stands on its own — a prerequisite
for the future AI Runtime.
"""

from __future__ import annotations

import pytest

from task_engine import (
    ExecutionPlan,
    TaskCategory,
    TaskDefinition,
    TaskEngine,
    TaskExecution,
    TaskExecutionMode,
    TaskInput,
    TaskLifecycle,
    TaskOutput,
    TaskPlanner,
    TaskPriority,
    TaskRegistry,
    TaskRequest,
    TaskResult,
    TaskStatus,
    TaskSummary,
    TaskTrace,
)
from task_engine.adapters import pipeline_response_to_task_result


# ── Registration ─────────────────────────────────────────────────────────────
def test_registry_registers_default_v1_tasks():
    engine = TaskEngine()
    definitions = {d.id for d in engine.list_definitions()}
    assert {
        "customer_analysis",
        "market_analysis",
        "recommendation_generation",
        "growth_strategy",
        "content_generation",
        "sales_analysis",
        "campaign_analysis",
    }.issubset(definitions)


def test_registry_rejects_duplicate_registration():
    registry = TaskRegistry()
    definition = TaskDefinition(
        id="custom", name="Custom", category=TaskCategory.GENERIC, intent="custom_intent",
    )
    registry.register(definition)
    with pytest.raises(ValueError):
        registry.register(definition)


def test_registry_resolves_by_intent_and_id():
    engine = TaskEngine()
    by_id = engine.get_definition("customer_analysis")
    assert by_id is not None and by_id.intent == "customer_analyze"
    by_intent = engine.registry.resolve_by_intent("customer_analyze")
    assert by_intent is not None and by_intent.id == "customer_analysis"


def test_future_task_registration_does_not_touch_engine():
    """A future capability (e.g. Image Intelligence) is added by registration only."""
    engine = TaskEngine()
    image_task = TaskDefinition(
        id="image_intelligence_generation",
        name="Image Intelligence",
        category=TaskCategory.IMAGE,
        intent="image_generate",
        required_capabilities=["image_gen_capability"],
        required_inputs=[TaskInput(name="prompt", kind="string", required=True)],
        expected_outputs=[TaskOutput(name="asset_url", kind="url")],
        execution_mode=TaskExecutionMode.ASYNC,
        priority=TaskPriority.HIGH,
    )
    engine.register(image_task)
    resolved = engine.get_definition("image_intelligence_generation")
    assert resolved is not None
    assert resolved.category is TaskCategory.IMAGE
    # No executor / planner change required — same call surface handles it.
    plan = engine.plan(TaskRequest(task_id="image_intelligence_generation", input={"prompt": "x"}))
    assert plan.intent == "image_generate"
    assert plan.steps and plan.steps[0].capability_id == "image_gen_capability"


# ── Planning ─────────────────────────────────────────────────────────────────
def test_planner_resolves_via_explicit_task_id():
    engine = TaskEngine()
    request = TaskRequest(task_id="customer_analysis", input={"customer_description": "شركة"})
    plan = engine.plan(request)
    assert plan.task_id == "customer_analysis"
    assert plan.intent == "customer_analyze"
    assert [s.capability_id for s in plan.steps] == ["customer_intelligence"]


def test_planner_resolves_via_intent():
    engine = TaskEngine()
    request = TaskRequest(intent="growth_execute", input={"request_text": "نحن نريد نموًا"})
    plan = engine.plan(request)
    assert plan.task_id == "growth_strategy"
    assert len(plan.steps) == 7  # 7 capabilities in growth_strategy


def test_planner_resolves_via_heuristic():
    engine = TaskEngine()
    plan = engine.plan(TaskRequest(input={"request_text": "أريد تحليل عميل جديد"}))
    assert plan.task_id == "customer_analysis"


def test_planner_falls_back_to_growth_strategy_by_default():
    engine = TaskEngine()
    plan = engine.plan(TaskRequest(input={"request_text": "شيء غير محدد"}))
    assert plan.task_id == "growth_strategy"


def test_planner_rejects_unknown_task_id():
    engine = TaskEngine()
    with pytest.raises(ValueError):
        engine.plan(TaskRequest(task_id="does_not_exist", input={}))


# ── Lifecycle ────────────────────────────────────────────────────────────────
def test_lifecycle_allows_full_happy_path():
    TaskLifecycle.assert_transition(TaskStatus.CREATED, TaskStatus.VALIDATED)
    TaskLifecycle.assert_transition(TaskStatus.VALIDATED, TaskStatus.PLANNED)
    TaskLifecycle.assert_transition(TaskStatus.PLANNED, TaskStatus.EXECUTING)
    TaskLifecycle.assert_transition(TaskStatus.EXECUTING, TaskStatus.COMPLETED)


@pytest.mark.parametrize(
    "current,target",
    [
        (TaskStatus.COMPLETED, TaskStatus.EXECUTING),
        (TaskStatus.FAILED, TaskStatus.COMPLETED),
        (TaskStatus.CREATED, TaskStatus.COMPLETED),
        (TaskStatus.VALIDATED, TaskStatus.EXECUTING),
        (TaskStatus.NEEDS_REVIEW, TaskStatus.COMPLETED),
    ],
)
def test_lifecycle_rejects_illegal_transitions(current, target):
    assert not TaskLifecycle.can_transition(current, target)
    with pytest.raises(ValueError):
        TaskLifecycle.assert_transition(current, target)


def test_lifecycle_reports_terminal_states():
    for terminal in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.NEEDS_REVIEW):
        assert TaskLifecycle.is_terminal(terminal)
    for non_terminal in (TaskStatus.CREATED, TaskStatus.VALIDATED, TaskStatus.PLANNED, TaskStatus.EXECUTING):
        assert not TaskLifecycle.is_terminal(non_terminal)


# ── Contracts ────────────────────────────────────────────────────────────────
def test_execution_contracts_serialise_cleanly():
    definition = TaskDefinition(
        id="t", name="T", category=TaskCategory.GENERIC, intent="t_intent",
        required_capabilities=["cap_a", "cap_b"],
        required_inputs=[TaskInput(name="x", kind="string", required=True)],
        expected_outputs=[TaskOutput(name="y", kind="string")],
    )
    trace = TaskTrace(run_id="r-1")
    trace.append(TaskStatus.CREATED, "hello")
    result = TaskResult(
        run_id="r-1", task_id="t", status=TaskStatus.COMPLETED, confidence=90.0, trace=trace,
    )
    # Round trip through JSON
    payload = result.model_dump(mode="json")
    assert payload["status"] == "completed"
    assert payload["trace"]["events"][0]["status"] == "created"
    # Definition
    assert definition.category is TaskCategory.GENERIC


# ── Executor (no-runner path) ────────────────────────────────────────────────
def test_executor_runs_full_lifecycle_without_runner():
    engine = TaskEngine()
    request = TaskRequest(
        task_id="customer_analysis",
        input={"customer_description": "شركة تحتاج هوية"},
    )
    result = engine.execute(request)
    assert result.status is TaskStatus.COMPLETED
    statuses = [event.status for event in result.trace.events]
    for expected in (TaskStatus.CREATED, TaskStatus.VALIDATED, TaskStatus.PLANNED, TaskStatus.EXECUTING, TaskStatus.COMPLETED):
        assert expected in statuses
    assert "customer_intelligence" in result.executed_capabilities


def test_executor_fails_when_required_input_missing():
    engine = TaskEngine()
    request = TaskRequest(task_id="customer_analysis", input={})  # missing customer_description
    result = engine.execute(request)
    assert result.status is TaskStatus.FAILED
    assert any(e["stage"] == "validate" for e in result.errors)


def test_executor_invokes_bound_runner_and_uses_its_output():
    engine = TaskEngine()

    def runner(context, plan):
        return {
            "decision": "TEST_decision",
            "next_actions": ["step-1", "step-2"],
            "confidence": 91.0,
            "_executed_capabilities": ["customer_intelligence"],
            "_reasoning": ["runner reasoned"],
        }

    request = TaskRequest(task_id="customer_analysis", input={"customer_description": "x"})
    result = engine.execute(request, runner=runner)
    assert result.status is TaskStatus.COMPLETED
    assert result.output["decision"] == "TEST_decision"
    assert result.next_actions == ["step-1", "step-2"]
    assert result.confidence == 91.0
    assert "runner reasoned" in result.reasoning
    # Internal control keys never leak into output.
    assert "_executed_capabilities" not in result.output


def test_executor_maps_low_confidence_to_needs_review():
    engine = TaskEngine()

    def low_confidence_runner(context, plan):
        return {"confidence": 30.0}

    request = TaskRequest(task_id="customer_analysis", input={"customer_description": "x"})
    result = engine.execute(request, runner=low_confidence_runner)
    assert result.status is TaskStatus.NEEDS_REVIEW


def test_executor_records_run_in_engine_ledger():
    engine = TaskEngine()
    engine.clear_runs()
    request = TaskRequest(task_id="customer_analysis", input={"customer_description": "x"})
    result = engine.execute(request)
    assert engine.get_run(result.run_id) is not None
    summaries = engine.list_runs()
    assert any(isinstance(s, TaskSummary) and s.run_id == result.run_id for s in summaries)


# ── Adapter (V1 → V2) ────────────────────────────────────────────────────────
def _fake_pipeline_response(*, confidence=82.0, errors=None, failed=None):
    return {
        "pipeline": {
            "primary_intent": "growth_execute",
            "task_type": "growth_execute",
            "executed_services": ["customer", "market", "growth"],
            "reasoning": ["r1"],
        },
        "analysis": {"customer_summary": "cs", "market_summary": "ms", "confidence": confidence},
        "recommendations": {"decision": "d", "next_actions": ["a"], "services": [], "campaign": [], "pricing": [], "confidence": confidence},
        "growth_plan": {"summary": "s", "decision": "gd", "sales": {}, "campaign": {}, "content": {}, "confidence": confidence},
        "next_steps": ["step-1"],
        "executed_processes": [
            {"process_id": "pid", "name": "PN", "state": "completed", "completed_capabilities": ["cap-a", "cap-b"], "failed_capabilities": [], "execution_sequence": ["cap-a", "cap-b"]},
        ],
        "business_process": {"run_id": "rr-1", "state": "completed", "failed_capabilities": failed or []},
        "service_results": {},
        "errors": errors or [],
    }


def test_adapter_maps_successful_pipeline_to_completed_task_result():
    result = pipeline_response_to_task_result(_fake_pipeline_response())
    assert result.status is TaskStatus.COMPLETED
    assert result.confidence == 82.0
    assert result.executed_capabilities == ["cap-a", "cap-b"]
    assert result.next_actions == ["step-1"]
    # Trace touches every canonical lifecycle point.
    statuses = [event.status for event in result.trace.events]
    for expected in (TaskStatus.CREATED, TaskStatus.VALIDATED, TaskStatus.PLANNED, TaskStatus.EXECUTING, TaskStatus.COMPLETED):
        assert expected in statuses


def test_adapter_maps_pipeline_errors_to_failed_task():
    result = pipeline_response_to_task_result(_fake_pipeline_response(errors=[{"message": "boom"}]))
    assert result.status is TaskStatus.FAILED
    assert result.errors and result.errors[0]["message"] == "boom"


def test_adapter_maps_failed_capabilities_to_needs_review():
    result = pipeline_response_to_task_result(_fake_pipeline_response(failed=["cap-b"]))
    assert result.status is TaskStatus.NEEDS_REVIEW
    assert "cap-b" in result.failed_capabilities


def test_adapter_maps_low_confidence_to_needs_review():
    result = pipeline_response_to_task_result(_fake_pipeline_response(confidence=40.0))
    assert result.status is TaskStatus.NEEDS_REVIEW


# ── Integration seam (pipeline module-level) ────────────────────────────────
def test_unified_pipeline_module_exposes_task_engine():
    """Guarantees the pipeline module carries the engine attribute — the
    integration seam. Never touches network / server."""
    from unified_workspace.pipeline import UnifiedRequestPipeline

    class _FakeOrchestrator:
        def execute(self, api_path, operation, payload):
            return {"services": {}, "selected_services": [], "executed_services": [], "shared_context": {}, "errors": []}

    pipeline = UnifiedRequestPipeline(_FakeOrchestrator())
    assert hasattr(pipeline, "task_engine")
    assert isinstance(pipeline.task_engine, TaskEngine)


def test_unified_pipeline_observes_run_via_task_engine():
    from unified_workspace.models import UnifiedWorkspaceRequest
    from unified_workspace.pipeline import UnifiedRequestPipeline

    class _FakeOrchestrator:
        def execute(self, api_path, operation, payload):
            return {
                "services": {
                    "customer": {"customer_profile": {"summary": "cs"}, "confidence_score": 75},
                    "market": {"market_summary": "ms", "confidence_score": 80},
                    "recommendation": {
                        "recommended_decision": "go",
                        "confidence_score": 80,
                        "recommended_services": [],
                        "recommended_campaign": [],
                        "recommended_pricing_strategy": [],
                        "recommended_next_actions": ["a"],
                    },
                    "growth": {"growth_summary": "gs", "growth_decision": "gd", "sales": {}, "campaign": {}, "content": {}, "unified_next_actions": ["u1"]},
                },
                "selected_services": ["customer", "market", "growth"],
                "executed_services": ["customer", "market", "growth"],
                "shared_context": {
                    "execution_plan": {"primary_intent": "growth_execute", "task_type": "growth_execute", "reasoning": []},
                    "business_process": {"process_id": "gp", "run_id": "rr", "name": "GP", "state": "completed", "completed_capabilities": ["c"], "failed_capabilities": [], "execution_sequence": ["c"]},
                },
                "errors": [],
            }

    pipeline = UnifiedRequestPipeline(_FakeOrchestrator())
    pipeline.task_engine.clear_runs()
    pipeline.run(UnifiedWorkspaceRequest(request_text="TEST_engine"))
    stats = pipeline.task_engine.stats()
    assert stats["recorded_runs"] == 1
    assert stats["by_status"].get("completed", 0) == 1
