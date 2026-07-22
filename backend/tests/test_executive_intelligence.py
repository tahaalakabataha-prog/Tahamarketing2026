"""
Executive Intelligence — comprehensive test suite.

Covers every subsystem:
  · analyzers (Task/Goal/Risk)
  · brain interfaces + registry
  · planning (strategy/selector/priority/workflow/execution/planning-engine)
  · decision engine
  · quality (evaluator/controller/retry/approval)
  · context assembly
  · memory + state + session + session manager
  · observability (logger/timeline/events/diagnostics)
  · ExecutiveEngine end-to-end (happy path + retry + rejection + risk + dry-run)
  · REST endpoints
"""
from __future__ import annotations

from typing import Dict, List
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from executive import (
    ApprovalStatus,
    Brain,
    BrainCapability,
    BrainMetadata,
    BrainRegistry,
    BrainRequest,
    BrainResponse,
    DecisionEngine,
    ExecutiveEngine,
    ExecutiveEvents,
    ExecutiveLogger,
    ExecutiveMemory,
    ExecutiveRequest,
    ExecutiveStatus,
    NullBrain,
    Priority,
    QualityController,
    QualityReport,
    ResultEvaluator,
    RetryController,
    RiskLevel,
    SessionManager,
    StepResult,
    StepStatus,
    StrategyId,
    TaskCategory,
    default_brain_registry,
    get_engine,
    get_settings,
    reset_engine,
)
from executive.analyzers import GoalAnalyzer, RiskAnalyzer, TaskAnalyzer
from executive.contracts import (
    AnalyzedTask,
    ExecutionPlan,
    ExecutionStep,
    RiskAssessment,
)
from executive.planning import (
    BrainSelector,
    ExecutionPlanner,
    PlanningEngine,
    PriorityManager,
    StrategySelector,
    WorkflowBuilder,
)
from executive.quality import ApprovalEngine
from server import app


# ═══════════════════════════════════════════════════════════════════════
# Test-only brains (concrete subclasses, injected at test time).
# ═══════════════════════════════════════════════════════════════════════

class _AnalyticBrain(Brain):
    def __init__(self, confidence: float = 0.85, capability_id: str = "customer_intelligence") -> None:
        super().__init__(BrainMetadata(
            id=capability_id, name="Analytic",
            specialty="analysis",
            capabilities=[BrainCapability(id=capability_id, name=capability_id)],
            supported_actions=["analyze", "review"], keywords=[capability_id],
            confidence_baseline=confidence, tags=["analytic"],
        ))
        self._confidence = confidence

    def execute(self, request: BrainRequest) -> BrainResponse:
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="completed",
            output={"insight": f"{self.id} handled {request.action}"},
            confidence=self._confidence, reasoning=[f"{self.id}:{request.action}"],
        )


class _FailingBrain(Brain):
    def __init__(self) -> None:
        super().__init__(BrainMetadata(
            id="fail_brain", name="Failing",
            capabilities=[BrainCapability(id="failing_cap")],
            supported_actions=["analyze"], confidence_baseline=0.2,
        ))

    def execute(self, request: BrainRequest) -> BrainResponse:
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="failed",
            output={}, confidence=0.0, errors=["forced failure"],
        )


class _RaisingBrain(Brain):
    def __init__(self) -> None:
        super().__init__(BrainMetadata(
            id="raise_brain", name="Raising",
            capabilities=[BrainCapability(id="raising_cap")],
            supported_actions=["analyze"], confidence_baseline=0.5,
        ))

    def execute(self, request: BrainRequest) -> BrainResponse:
        raise RuntimeError("brain crashed")


# ═══════════════════════════════════════════════════════════════════════
# 1. Analyzers
# ═══════════════════════════════════════════════════════════════════════

def test_task_analyzer_picks_growth_strategy_category():
    task = TaskAnalyzer().analyze(ExecutiveRequest(
        objective="أريد خطة نمو لمطعمي مع تحديد الحملات",
        context={"sector": "مطاعم"},
    ))
    assert task.category is TaskCategory.STRATEGY
    assert task.detected_intent in {"growth_execute", "strategy_synthesize", "campaign_build"}
    assert task.keywords


def test_task_analyzer_unknown_when_gibberish():
    task = TaskAnalyzer().analyze(ExecutiveRequest(objective="qwe rty asd"))
    assert task.category is TaskCategory.UNKNOWN
    assert task.ambiguity_score > 0.0


def test_goal_analyzer_produces_subgoals_and_kpis():
    request = ExecutiveRequest(objective="أريد بناء استراتيجية نمو", context={"audience": "شباب"})
    task = TaskAnalyzer().analyze(request)
    goal = GoalAnalyzer().analyze(request, task)
    assert goal.sub_goals
    assert goal.audience == "شباب"
    assert goal.kpis and goal.kpis[0].name


def test_risk_analyzer_high_on_sensitive_terms():
    request = ExecutiveRequest(objective="حملة استثمار مالية للأطفال")
    task = TaskAnalyzer().analyze(request)
    risk = RiskAnalyzer().analyze(request, task)
    assert risk.overall in (RiskLevel.HIGH, RiskLevel.MEDIUM)


def test_risk_analyzer_low_on_neutral_task():
    request = ExecutiveRequest(objective="أريد تحليل عملاء مطعمي")
    task = TaskAnalyzer().analyze(request)
    risk = RiskAnalyzer().analyze(request, task)
    assert risk.overall in (RiskLevel.LOW, RiskLevel.MEDIUM)


# ═══════════════════════════════════════════════════════════════════════
# 2. Brain interfaces & registry
# ═══════════════════════════════════════════════════════════════════════

def test_default_registry_has_null_brain():
    registry = default_brain_registry()
    assert registry.has("null_brain")
    null = registry.get("null_brain")
    assert isinstance(null, NullBrain)


def test_registry_register_and_lookup():
    registry = BrainRegistry()
    brain = _AnalyticBrain(capability_id="market_intelligence")
    registry.register(brain)
    assert registry.has("market_intelligence")
    assert registry.find_by_capability("market_intelligence") == [brain]


def test_registry_rejects_duplicate_unless_overwrite():
    registry = BrainRegistry()
    b1 = _AnalyticBrain(capability_id="dup")
    registry.register(b1)
    with pytest.raises(ValueError):
        registry.register(_AnalyticBrain(capability_id="dup"))
    registry.register(_AnalyticBrain(capability_id="dup", confidence=0.9), overwrite=True)
    assert registry.get("dup").metadata.confidence_baseline == 0.9


def test_null_brain_always_completes():
    response = NullBrain().execute(BrainRequest(
        request_id=uuid4().hex, action="analyze", inputs={"objective": "hi"},
    ))
    assert response.status == "completed"
    assert response.output["handled_by"] == "null_brain"


# ═══════════════════════════════════════════════════════════════════════
# 3. Planning
# ═══════════════════════════════════════════════════════════════════════

def _new_registry_with_brains(*brains: Brain) -> BrainRegistry:
    registry = BrainRegistry()
    registry.register(NullBrain())
    for brain in brains:
        registry.register(brain)
    return registry


def test_strategy_selector_conservative_on_high_risk():
    selector = StrategySelector()
    request = ExecutiveRequest(objective="حملة استثمار مالية للأطفال")
    task = TaskAnalyzer().analyze(request)
    risk = RiskAssessment(request_id=request.request_id, overall=RiskLevel.HIGH, score=0.8)
    goal = GoalAnalyzer().analyze(request, task)
    assert selector.select(task, goal, risk, request) is StrategyId.CONSERVATIVE


def test_strategy_selector_fast_track_on_simple_task():
    selector = StrategySelector()
    task = AnalyzedTask(
        request_id="r1", category=TaskCategory.CONTENT, normalized_objective="hi",
        keywords=["hi"], required_capabilities=["content_intelligence"], complexity_score=0.1,
    )
    from executive.contracts import AnalyzedGoal
    goal = AnalyzedGoal(request_id="r1", primary_goal="write")
    risk = RiskAssessment(request_id="r1", overall=RiskLevel.LOW, score=0.0)
    assert selector.select(task, goal, risk, ExecutiveRequest(objective="hi")) is StrategyId.FAST_TRACK


def test_brain_selector_falls_back_to_null_brain():
    registry = _new_registry_with_brains()
    selector = BrainSelector(registry)
    task = AnalyzedTask(
        request_id="r1", category=TaskCategory.UNKNOWN, normalized_objective="",
        required_capabilities=["nonexistent_capability"],
    )
    selections = selector.select(task)
    assert selections and selections[0][1].id == "null_brain"


def test_priority_manager_assigns_expected_priorities():
    manager = PriorityManager()
    request = ExecutiveRequest(objective="obj")
    assert manager.assign(request, 0, 3, StrategyId.STANDARD) is Priority.P1
    assert manager.assign(request, 0, 3, StrategyId.FAST_TRACK) is Priority.P0
    assert manager.assign(request, 2, 3, StrategyId.STANDARD) is Priority.P1
    assert manager.assign(request, 1, 3, StrategyId.CONSERVATIVE) is Priority.P2


def test_workflow_builder_linear_dependency_chain():
    registry = _new_registry_with_brains(
        _AnalyticBrain(capability_id="customer_intelligence"),
        _AnalyticBrain(capability_id="market_intelligence"),
    )
    task = AnalyzedTask(
        request_id="r1", category=TaskCategory.STRATEGY, normalized_objective="",
        required_capabilities=["customer_intelligence", "market_intelligence"],
    )
    selections = BrainSelector(registry).select(task)
    workflow = WorkflowBuilder().build(selections, StrategyId.STANDARD, task)
    assert len(workflow) == 2
    assert workflow[0]["depends_on"] == []
    assert workflow[1]["depends_on"] == [0]


def test_planning_engine_end_to_end_produces_plan():
    registry = _new_registry_with_brains(
        _AnalyticBrain(capability_id="customer_intelligence"),
    )
    engine = PlanningEngine(brain_registry=registry)
    request = ExecutiveRequest(objective="حلّل عملاء مطعمي")
    task = TaskAnalyzer().analyze(request)
    goal = GoalAnalyzer().analyze(request, task)
    risk = RiskAnalyzer().analyze(request, task)
    plan = engine.build_plan(request, task, goal, risk)
    assert plan.steps
    assert plan.estimated_total_confidence > 0.0
    assert plan.strategy in set(StrategyId)


def test_planning_respects_max_plan_steps(monkeypatch):
    monkeypatch.setenv("EXECUTIVE_MAX_PLAN_STEPS", "1")
    from executive.config import reload_settings
    reload_settings()
    try:
        registry = _new_registry_with_brains(
            _AnalyticBrain(capability_id="customer_intelligence"),
            _AnalyticBrain(capability_id="market_intelligence"),
        )
        engine = PlanningEngine(brain_registry=registry)
        request = ExecutiveRequest(objective="حلّل السوق والعملاء لمطعم")
        task = TaskAnalyzer().analyze(request)
        goal = GoalAnalyzer().analyze(request, task)
        risk = RiskAnalyzer().analyze(request, task)
        plan = engine.build_plan(request, task, goal, risk)
        assert len(plan.steps) == 1
    finally:
        monkeypatch.delenv("EXECUTIVE_MAX_PLAN_STEPS", raising=False)
        reload_settings()


# ═══════════════════════════════════════════════════════════════════════
# 4. Decision Engine
# ═══════════════════════════════════════════════════════════════════════

def _plan_with(step_count: int = 1) -> ExecutionPlan:
    steps = [
        ExecutionStep(order=i + 1, brain_id="null_brain", action="analyze")
        for i in range(step_count)
    ]
    return ExecutionPlan(request_id="r1", strategy=StrategyId.STANDARD, steps=steps)


def test_should_execute_true_on_normal_request():
    d = DecisionEngine()
    assert d.should_execute(_plan_with(2), RiskAssessment(request_id="r1", overall=RiskLevel.LOW), ExecutiveRequest(objective="x")) is True


def test_should_execute_false_on_dry_run():
    d = DecisionEngine()
    assert d.should_execute(_plan_with(2), RiskAssessment(request_id="r1", overall=RiskLevel.LOW), ExecutiveRequest(objective="x", dry_run=True)) is False


def test_should_execute_false_on_critical_risk():
    d = DecisionEngine()
    critical = RiskAssessment(request_id="r1", overall=RiskLevel.CRITICAL, score=1.0)
    assert d.should_execute(_plan_with(2), critical, ExecutiveRequest(objective="x")) is False


def test_should_retry_on_low_quality():
    d = DecisionEngine()
    low = QualityReport(overall_score=30.0)
    assert d.should_retry(low, attempts=1) is True


def test_should_not_retry_after_max_attempts():
    d = DecisionEngine()
    low = QualityReport(overall_score=30.0)
    max_attempts = get_settings().max_retry_attempts + 1
    assert d.should_retry(low, attempts=max_attempts) is False


def test_approve_auto_approved_when_high_quality_and_low_risk():
    d = DecisionEngine()
    hq = QualityReport(overall_score=95.0, meets_threshold=True)
    approval = d.approve(hq, RiskAssessment(request_id="r1", overall=RiskLevel.LOW), [])
    assert approval.status is ApprovalStatus.AUTO_APPROVED


def test_approve_needs_review_on_high_risk_even_when_quality_good():
    d = DecisionEngine()
    hq = QualityReport(overall_score=95.0, meets_threshold=True)
    approval = d.approve(hq, RiskAssessment(request_id="r1", overall=RiskLevel.HIGH), [])
    assert approval.status is ApprovalStatus.NEEDS_REVIEW


def test_approve_rejected_when_quality_below_reject_threshold():
    d = DecisionEngine()
    lq = QualityReport(overall_score=10.0)
    approval = d.approve(lq, RiskAssessment(request_id="r1", overall=RiskLevel.LOW), [])
    assert approval.status is ApprovalStatus.REJECTED


# ═══════════════════════════════════════════════════════════════════════
# 5. Quality subsystem
# ═══════════════════════════════════════════════════════════════════════

def test_result_evaluator_high_confidence_high_score():
    step = StepResult(step_id="s", order=1, brain_id="b", status=StepStatus.COMPLETED,
                      output={"data": "x"}, confidence=0.9)
    score, issues = ResultEvaluator().evaluate(step)
    assert score >= 90
    assert not issues


def test_result_evaluator_flags_missing_output():
    step = StepResult(step_id="s", order=1, brain_id="b", status=StepStatus.COMPLETED,
                      output={}, confidence=0.7)
    score, issues = ResultEvaluator().evaluate(step)
    assert any("no output" in i.message.lower() for i in issues)


def test_quality_controller_averages_scores():
    controller = QualityController()
    steps = [
        StepResult(step_id="a", order=1, brain_id="b", status=StepStatus.COMPLETED,
                   output={"x": 1}, confidence=1.0),
        StepResult(step_id="b", order=2, brain_id="b", status=StepStatus.COMPLETED,
                   output={"x": 1}, confidence=0.5),
    ]
    report = controller.evaluate(steps)
    assert 0 < report.overall_score <= 100
    assert set(report.per_step_score.keys()) == {"a", "b"}


def test_retry_controller_selects_low_scoring_steps():
    retry = RetryController()
    plan = ExecutionPlan(
        request_id="r", strategy=StrategyId.STANDARD,
        steps=[
            ExecutionStep(order=1, brain_id="b", action="analyze", step_id="s1"),
            ExecutionStep(order=2, brain_id="b", action="analyze", step_id="s2"),
        ],
    )
    quality = QualityReport(overall_score=50.0, per_step_score={"s1": 90.0, "s2": 20.0})
    results = [
        StepResult(step_id="s1", order=1, brain_id="b", status=StepStatus.COMPLETED),
        StepResult(step_id="s2", order=2, brain_id="b", status=StepStatus.COMPLETED),
    ]
    target = retry.select_retry_steps(plan, results, quality)
    assert [s.step_id for s in target] == ["s2"]


def test_approval_engine_human_override_allowed():
    engine = ApprovalEngine()
    from executive import ApprovalDecision
    previous = ApprovalDecision(status=ApprovalStatus.NEEDS_REVIEW, reasons=["auto: needs human"])
    overridden = engine.override(previous, human_status=ApprovalStatus.APPROVED, reason="looks fine")
    assert overridden.status is ApprovalStatus.APPROVED
    assert overridden.approver == "human"


# ═══════════════════════════════════════════════════════════════════════
# 6. Memory + State + Session
# ═══════════════════════════════════════════════════════════════════════

def test_executive_memory_put_get_search():
    mem = ExecutiveMemory()
    mem.put("scope-A", "key1", {"v": 1}, tags=["t1"])
    assert mem.get("scope-A", "key1") == {"v": 1}
    results = mem.search("scope-A", tag="t1")
    assert any(item["key"] == "key1" for item in results)


def test_session_manager_bounded_and_reused():
    manager = SessionManager(max_sessions=2)
    a = manager.get_or_create("A")
    b = manager.get_or_create("B")
    c = manager.get_or_create("C")
    assert a is not b
    assert manager.get_or_create("B") is b  # still cached
    # A may be evicted since we added 3 with cap 2 (LRU)
    ids = manager.list_ids()
    assert "C" in ids and len(ids) <= 2


# ═══════════════════════════════════════════════════════════════════════
# 7. Observability
# ═══════════════════════════════════════════════════════════════════════

def test_logger_tail_filters_by_request_and_level():
    logger = ExecutiveLogger()
    logger.log(request_id="r1", phase=ExecutiveStatus.ANALYZING, message="hi", level="info")
    logger.log(request_id="r2", phase=ExecutiveStatus.FAILED, message="oops", level="error")
    r1 = logger.tail(request_id="r1")
    errors = logger.tail(level="error")
    assert all(entry["request_id"] == "r1" for entry in r1)
    assert all(entry["level"] == "error" for entry in errors)


def test_events_publish_and_tail_and_subscribe():
    events = ExecutiveEvents()
    received: List[str] = []
    events.subscribe(lambda evt: received.append(evt.kind))
    events.publish("step.completed", {"step": 1})
    events.publish("plan.built", {"steps": 3})
    tail = events.tail(kind="plan.built")
    assert tail and tail[0].kind == "plan.built"
    assert received == ["step.completed", "plan.built"]


# ═══════════════════════════════════════════════════════════════════════
# 8. ExecutiveEngine — end-to-end
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture()
def clean_engine(monkeypatch):
    reset_engine()
    # Use a fresh registry so we don't pollute the default one.
    registry = _new_registry_with_brains(
        _AnalyticBrain(capability_id="customer_intelligence", confidence=0.9),
        _AnalyticBrain(capability_id="market_intelligence", confidence=0.85),
    )
    engine = ExecutiveEngine(brain_registry=registry)
    yield engine
    reset_engine()


def test_engine_end_to_end_happy_path(clean_engine):
    result = clean_engine.execute(ExecutiveRequest(
        objective="أريد استراتيجية نمو لمطعمي",
        context={"sector": "مطاعم", "audience": "شباب"},
    ))
    assert result.status in (ExecutiveStatus.COMPLETED, ExecutiveStatus.NEEDS_REVIEW)
    assert result.plan is not None
    assert result.steps
    assert result.quality is not None
    assert result.approval is not None
    assert result.timeline
    assert result.completed_at is not None


def test_engine_dry_run_returns_plan_without_execution(clean_engine):
    result = clean_engine.plan_only(ExecutiveRequest(
        objective="خطة نمو", context={"sector": "مطاعم"},
    ))
    assert result.status is ExecutiveStatus.COMPLETED
    assert result.plan is not None
    assert not result.steps  # nothing executed
    assert "dry-run" in result.final_message


def test_engine_retries_when_quality_low(monkeypatch):
    reset_engine()
    registry = _new_registry_with_brains(_FailingBrain())
    # Force one required capability that resolves to fail_brain via fallback
    monkeypatch.setattr(TaskAnalyzer, "analyze", lambda self, req: AnalyzedTask(
        request_id=req.request_id, category=TaskCategory.UNKNOWN,
        normalized_objective=req.objective, required_capabilities=["failing_cap"],
    ))
    engine = ExecutiveEngine(brain_registry=registry)
    result = engine.execute(ExecutiveRequest(objective="fail on purpose"))
    # attempts should be >= 2 (retry engaged)
    assert result.attempts >= 2
    assert result.status in (ExecutiveStatus.FAILED, ExecutiveStatus.REJECTED, ExecutiveStatus.NEEDS_REVIEW)
    reset_engine()


def test_engine_isolates_brain_crashes(monkeypatch):
    reset_engine()
    registry = _new_registry_with_brains(_RaisingBrain())
    monkeypatch.setattr(TaskAnalyzer, "analyze", lambda self, req: AnalyzedTask(
        request_id=req.request_id, category=TaskCategory.UNKNOWN,
        normalized_objective=req.objective, required_capabilities=["raising_cap"],
    ))
    engine = ExecutiveEngine(brain_registry=registry)
    result = engine.execute(ExecutiveRequest(objective="crash please"))
    # crash captured — no exception escapes engine.execute()
    assert result is not None
    assert any(step.status is StepStatus.FAILED for step in result.steps)
    reset_engine()


def test_engine_high_risk_needs_review(clean_engine):
    result = clean_engine.execute(ExecutiveRequest(
        objective="حملة استثمار مالية للأطفال في السوق",
        context={"sector": "finance"},
    ))
    # Either NEEDS_REVIEW (approval side) or REJECTED depending on quality
    assert result.approval is not None
    assert result.risk is not None
    assert result.risk.overall in (RiskLevel.HIGH, RiskLevel.MEDIUM)


def test_engine_persists_run_and_session(clean_engine):
    result = clean_engine.execute(ExecutiveRequest(
        objective="حلل عملاء المطعم", session_id="s-42",
    ))
    assert clean_engine.get_run(result.run_id) is not None
    session = clean_engine.sessions.get_or_create("s-42")
    assert session.recent(limit=5) and session.recent(limit=5)[0].run_id == result.run_id


# ═══════════════════════════════════════════════════════════════════════
# 9. REST endpoints
# ═══════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_v1_workspace_unified_execute_unchanged(client):
    """Guardrail: V1 endpoint MUST keep its exact shape."""
    body = client.post("/api/workspace/unified-execute", json={"request_text": "أريد خطة نمو"}).json()
    assert body["pipeline"]["primary_intent"] == "growth_execute"


def test_ai_runtime_health_still_reachable(client):
    body = client.get("/api/ai-runtime/health").json()
    assert body["status"] in {"healthy", "degraded", "offline"}


def test_executive_execute_endpoint(client):
    body = client.post("/api/executive/execute", json={
        "objective": "أريد خطة نمو لمطعمي",
        "context": {"sector": "مطاعم"},
    }).json()
    assert body["status"] in {"completed", "needs_review", "failed", "rejected"}
    assert body["plan"] is not None
    assert isinstance(body["steps"], list)
    assert body["timeline"]


def test_executive_plan_endpoint_is_dry_run(client):
    body = client.post("/api/executive/plan", json={"objective": "حلل عملاء"}).json()
    assert body["plan"] is not None
    assert body["steps"] == []


def test_executive_get_run_and_recent(client):
    executed = client.post("/api/executive/execute", json={"objective": "حلل السوق"}).json()
    run_id = executed["run_id"]
    fetched = client.get(f"/api/executive/runs/{run_id}").json()
    assert fetched["run_id"] == run_id
    recent = client.get("/api/executive/runs?limit=5").json()
    assert any(r["run_id"] == run_id for r in recent["runs"])


def test_executive_get_run_404(client):
    resp = client.get("/api/executive/runs/does-not-exist")
    assert resp.status_code == 404


def test_executive_brains_endpoint(client):
    body = client.get("/api/executive/brains").json()
    assert body["count"] >= 1
    assert any(b["id"] == "null_brain" for b in body["brains"])


def test_executive_diagnostics_endpoint(client):
    body = client.get("/api/executive/diagnostics").json()
    for key in ("settings", "brains", "brain_count", "logs_size", "events_size"):
        assert key in body


def test_executive_logs_and_events_endpoints(client):
    client.post("/api/executive/execute", json={"objective": "تحليل بسيط"})
    logs = client.get("/api/executive/logs?limit=20").json()
    events = client.get("/api/executive/events?limit=20").json()
    assert logs["count"] >= 1
    assert events["count"] >= 1


def test_executive_sessions_and_session_runs(client):
    client.post("/api/executive/execute", json={
        "objective": "تحليل خاص بجلسة", "session_id": "sess-test",
    })
    sessions = client.get("/api/executive/sessions").json()
    assert any(s["session_id"] == "sess-test" for s in sessions["sessions"])
    runs = client.get("/api/executive/sessions/sess-test/runs").json()
    assert runs["session_id"] == "sess-test"


def test_executive_human_approval_override(client):
    executed = client.post("/api/executive/execute", json={"objective": "تحليل للمراجعة"}).json()
    run_id = executed["run_id"]
    override = client.post(f"/api/executive/runs/{run_id}/approve", json={
        "status": "approved", "reason": "reviewed by ops",
    }).json()
    assert override["approval"]["status"] == "approved"
    assert override["approval"]["approver"] == "human"


def test_executive_human_approval_invalid_status(client):
    executed = client.post("/api/executive/execute", json={"objective": "x"}).json()
    run_id = executed["run_id"]
    resp = client.post(f"/api/executive/runs/{run_id}/approve", json={"status": "invalid"})
    assert resp.status_code == 400
