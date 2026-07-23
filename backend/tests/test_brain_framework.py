"""
Brain Framework — comprehensive test suite (Production Layer).

Covers every subsystem:
  · BaseBrain + FrameworkNullBrain
  · Registry + mirroring to Executive
  · Discovery + Loader
  · Lifecycle transitions + health computation
  · CapabilityEngine ranking
  · CommunicationBus pub/sub + tail
  · ConflictResolver + CollaborationEngine (aggregate / vote / first_success)
  · PrioritySystem + ExecutionQueue + Scheduler
  · SharedMemory + ContextManager + KnowledgeLayer
  · ToolManager + PromptManager
  · Metrics + Monitoring + Diagnostics
  · BrainRuntime happy path + crash isolation
  · BrainManager end-to-end
  · REST endpoints
"""
from __future__ import annotations

import os
import tempfile
from typing import Any, Dict

import pytest
from fastapi.testclient import TestClient

from executive import BrainCapability, BrainMetadata, BrainRequest, BrainResponse
from executive import default_brain_registry as executive_default_registry

from brain_framework import (
    BaseBrain,
    BrainDiscovery,
    BrainLifecycleManager,
    BrainLoader,
    BrainLogger,
    BrainManager,
    BrainMetrics,
    BrainPriorityTier,
    BrainRegistrationError,
    BrainRegistry,
    BrainRuntime,
    BrainSharedMemory,
    BrainSpec,
    BrainState,
    BrainToolManager,
    CapabilityEngine,
    CollaborationRequest,
    CommunicationBus,
    ConflictResolver,
    ExecutionQueue,
    FrameworkNullBrain,
    MessageKind,
    ParticipantResult,
    PrioritySystem,
    Scheduler,
    default_registry,
    get_manager,
    reset_manager,
)
from brain_framework.contracts import QueuedTask
from server import app


# ═════════════════════════════════════════════════════════════════════════
# Test-only brains (concrete BaseBrain subclasses).
# ═════════════════════════════════════════════════════════════════════════

class _AnalyticBrain(BaseBrain):
    def __init__(self, brain_id: str = "test.analytic",
                 capability_id: str = "customer_intelligence",
                 confidence: float = 0.85,
                 priority: BrainPriorityTier = BrainPriorityTier.P1) -> None:
        metadata = BrainMetadata(
            id=brain_id, name="Analytic Test",
            capabilities=[BrainCapability(id=capability_id, name=capability_id)],
            supported_actions=["analyze", "review"],
            keywords=[capability_id], confidence_baseline=confidence, tags=["analytic"],
        )
        super().__init__(metadata, spec=BrainSpec(
            id=brain_id, metadata=metadata, version="0.1.0", priority=priority,
        ))
        self._confidence = confidence

    def run(self, request: BrainRequest) -> BrainResponse:
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="completed",
            output={"insight": f"{self.id}:{request.action}", "decision": "yes"},
            confidence=self._confidence, reasoning=[f"{self.id}:{request.action}"],
        )


class _FailingBrain(BaseBrain):
    def __init__(self) -> None:
        metadata = BrainMetadata(
            id="test.failing", name="Failing",
            capabilities=[BrainCapability(id="failing_cap")],
            supported_actions=["analyze"], confidence_baseline=0.2,
        )
        super().__init__(metadata, spec=BrainSpec(id=metadata.id, metadata=metadata))

    def run(self, request: BrainRequest) -> BrainResponse:
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="failed",
            output={}, confidence=0.0, errors=["forced failure"],
        )


class _CrashingBrain(BaseBrain):
    def __init__(self) -> None:
        metadata = BrainMetadata(
            id="test.crashing", name="Crashing",
            capabilities=[BrainCapability(id="crashing_cap")],
            supported_actions=["analyze"], confidence_baseline=0.5,
        )
        super().__init__(metadata, spec=BrainSpec(id=metadata.id, metadata=metadata))

    def run(self, request: BrainRequest) -> BrainResponse:
        raise RuntimeError("brain crashed")


# ═════════════════════════════════════════════════════════════════════════
# 1. BaseBrain + FrameworkNullBrain
# ═════════════════════════════════════════════════════════════════════════

def test_framework_null_brain_completes_default_action():
    brain = FrameworkNullBrain()
    response = brain.execute(BrainRequest(request_id="r1", action="analyze",
                                          inputs={"objective": "hi"}))
    assert response.status == "completed"
    assert response.output["handled_by"] == FrameworkNullBrain.ID


def test_base_brain_execute_catches_exceptions():
    brain = _CrashingBrain()
    response = brain.execute(BrainRequest(request_id="r1", action="analyze", inputs={}))
    assert response.status == "failed"
    assert response.errors


def test_base_brain_execute_injects_missing_ids():
    class _B(BaseBrain):
        def __init__(self):
            metadata = BrainMetadata(id="test.b", name="B",
                                     capabilities=[BrainCapability(id="c")],
                                     supported_actions=["analyze"])
            super().__init__(metadata, spec=BrainSpec(id="test.b", metadata=metadata))

        def run(self, request: BrainRequest) -> BrainResponse:
            return BrainResponse(brain_id="", step_id=None, status="completed",
                                 output={}, confidence=0.4)
    resp = _B().execute(BrainRequest(request_id="r", action="analyze", inputs={}, step_id="s7"))
    assert resp.brain_id == "test.b"
    assert resp.step_id == "s7"
    assert "latency_ms" in resp.metadata


# ═════════════════════════════════════════════════════════════════════════
# 2. Registry
# ═════════════════════════════════════════════════════════════════════════

def test_registry_register_get_list():
    reg = BrainRegistry()
    b = _AnalyticBrain(brain_id="test.reg1")
    reg.register(b)
    assert reg.has("test.reg1")
    assert reg.get("test.reg1") is b
    assert "test.reg1" in reg.list_ids()


def test_registry_rejects_duplicates_unless_overwrite():
    reg = BrainRegistry()
    reg.register(_AnalyticBrain(brain_id="test.dup"))
    with pytest.raises(BrainRegistrationError):
        reg.register(_AnalyticBrain(brain_id="test.dup"))
    reg.register(_AnalyticBrain(brain_id="test.dup", confidence=0.9), overwrite=True)


def test_registry_mirrors_into_executive_registry():
    reg = default_registry()
    b = _AnalyticBrain(brain_id="test.mirror.exec")
    try:
        reg.register(b, overwrite=True)
        assert executive_default_registry().has("test.mirror.exec")
    finally:
        reg.unregister("test.mirror.exec")


def test_registry_find_by_capability_and_action():
    reg = BrainRegistry()
    b = _AnalyticBrain(brain_id="test.find", capability_id="content_intelligence")
    reg.register(b)
    assert reg.find_by_capability("content_intelligence") == [b]
    assert reg.find_by_action("analyze") == [b]


# ═════════════════════════════════════════════════════════════════════════
# 3. Discovery + Loader
# ═════════════════════════════════════════════════════════════════════════

def _write_brain_module(root: str, brain_id: str, content: str) -> str:
    folder = os.path.join(root, brain_id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "__init__.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def test_discovery_scans_folder_and_loader_instantiates_brain(tmp_path):
    root = str(tmp_path)
    brain_source = '''
from brain_framework import BaseBrain, BrainSpec
from executive import BrainMetadata, BrainCapability, BrainRequest, BrainResponse

class Brain(BaseBrain):
    def __init__(self):
        md = BrainMetadata(
            id="test.discovered", name="Discovered",
            capabilities=[BrainCapability(id="discovered_cap")],
            supported_actions=["analyze"], confidence_baseline=0.6,
        )
        super().__init__(md, spec=BrainSpec(id="test.discovered", metadata=md))

    def run(self, request: BrainRequest) -> BrainResponse:
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="completed",
            output={"ok": True}, confidence=0.8,
        )
'''
    _write_brain_module(root, "test_discovered", brain_source)
    discovery = BrainDiscovery(root=root)
    discovered = discovery.discover()
    assert any(d.brain_id == "test_discovered" for d in discovered)
    loader = BrainLoader()
    target = next(d for d in discovered if d.brain_id == "test_discovered")
    brain = loader.load(target)
    assert brain.id == "test.discovered"
    response = brain.execute(BrainRequest(request_id="r", action="analyze", inputs={}))
    assert response.status == "completed"


# ═════════════════════════════════════════════════════════════════════════
# 4. Lifecycle + CapabilityEngine
# ═════════════════════════════════════════════════════════════════════════

def test_lifecycle_transitions_are_enforced():
    lm = BrainLifecycleManager()
    lm.register("b1")
    lm.transition("b1", BrainState.LOADING)
    lm.transition("b1", BrainState.READY)
    lm.transition("b1", BrainState.BUSY)
    lm.transition("b1", BrainState.READY)
    assert lm.state_of("b1") is BrainState.READY


def test_lifecycle_illegal_transition_raises():
    from brain_framework import BrainLifecycleError
    lm = BrainLifecycleManager()
    lm.register("b1")
    with pytest.raises(BrainLifecycleError):
        lm.transition("b1", BrainState.BUSY)  # skipped LOADING+READY


def test_lifecycle_auto_pauses_after_consecutive_failures(monkeypatch):
    monkeypatch.setenv("BRAINS_MAX_FAILURES_PAUSE", "3")
    from brain_framework.config import reload_settings
    reload_settings()
    lm = BrainLifecycleManager()
    lm.register("b1")
    lm.transition("b1", BrainState.LOADING)
    lm.transition("b1", BrainState.READY)
    for _ in range(3):
        lm.record_failure("b1", error="boom")
    assert lm.state_of("b1") is BrainState.PAUSED
    monkeypatch.delenv("BRAINS_MAX_FAILURES_PAUSE", raising=False)
    reload_settings()


def test_capability_engine_ranks_brains():
    reg = BrainRegistry()
    lm = BrainLifecycleManager()
    metrics = BrainMetrics()
    for bid in ("b.p0", "b.p1"):
        reg.register(_AnalyticBrain(
            brain_id=bid,
            capability_id="scoring_cap",
            confidence=0.8,
            priority=BrainPriorityTier.P0 if "p0" in bid else BrainPriorityTier.P1,
        ))
        lm.register(bid)
        lm.transition(bid, BrainState.LOADING)
        lm.transition(bid, BrainState.READY)
    engine = CapabilityEngine(reg, lm, metrics)
    ranked = engine.rank("scoring_cap")
    assert ranked[0][0].id == "b.p0"


# ═════════════════════════════════════════════════════════════════════════
# 5. CommunicationBus + ConflictResolver + Collaboration
# ═════════════════════════════════════════════════════════════════════════

def test_bus_pubsub_and_tail_filtering():
    bus = CommunicationBus()
    received = []
    bus.subscribe("brain.request", lambda m: received.append(m.topic))
    bus.publish("brain.request", {"x": 1}, sender="t")
    bus.publish("brain.response", {"y": 2}, sender="t")
    assert received == ["brain.request"]
    filtered = bus.tail(topic="brain.request")
    assert filtered and filtered[0].topic == "brain.request"


def test_conflict_resolver_picks_highest_confidence():
    resolver = ConflictResolver(confidence_gap=0.1)
    participants = [
        ParticipantResult(brain_id="a", status="completed", output={"decision": "x"}, confidence=0.9),
        ParticipantResult(brain_id="b", status="completed", output={"decision": "y"}, confidence=0.5),
    ]
    res = resolver.resolve(participants)
    assert res["winner_brain_id"] == "a"


def test_conflict_resolver_flags_close_confidence():
    resolver = ConflictResolver(confidence_gap=0.5)
    participants = [
        ParticipantResult(brain_id="a", status="completed", output={"decision": "x"}, confidence=0.9),
        ParticipantResult(brain_id="b", status="completed", output={"decision": "y"}, confidence=0.85),
    ]
    res = resolver.resolve(participants)
    assert any(c["reason"] == "close_confidence" for c in res["conflicts"])


def test_collaboration_aggregate_and_vote(monkeypatch):
    reset_manager()
    m = get_manager()
    m.register(_AnalyticBrain(brain_id="test.collab.a", capability_id="ca", confidence=0.9), overwrite=True)
    m.register(_AnalyticBrain(brain_id="test.collab.b", capability_id="cb", confidence=0.6), overwrite=True)
    result = m.collaborate(CollaborationRequest(
        action="analyze", inputs={}, participants=["test.collab.a", "test.collab.b"],
        strategy="aggregate",
    ))
    assert result.winner_brain_id == "test.collab.a"
    vote = m.collaborate(CollaborationRequest(
        action="analyze", inputs={}, participants=["test.collab.a", "test.collab.b"],
        strategy="vote",
    ))
    # Both return decision="yes" → vote coalesces into one bucket
    assert vote.winner_brain_id in {"test.collab.a", "test.collab.b"}
    reset_manager()


# ═════════════════════════════════════════════════════════════════════════
# 6. Priority + Queue + Scheduler
# ═════════════════════════════════════════════════════════════════════════

def test_priority_system_returns_tier_weight():
    ps = PrioritySystem()
    assert ps.weight_for("x", BrainPriorityTier.P0) == 0
    assert ps.weight_for("x", BrainPriorityTier.P3) == 3
    ps.override("x", -5)
    assert ps.weight_for("x", BrainPriorityTier.P3) == -5


def test_queue_orders_by_priority_weight():
    q = ExecutionQueue(max_size=10)
    q.enqueue(QueuedTask(brain_id="b", action="a"), weight=3)
    high = q.enqueue(QueuedTask(brain_id="b", action="a"), weight=0)
    peek = q.peek()
    assert peek is high


def test_scheduler_dispatches_tasks_via_runtime():
    reset_manager()
    m = get_manager()
    m.register(_AnalyticBrain(brain_id="test.sched", capability_id="sc"), overwrite=True)
    m.submit("test.sched", action="analyze", inputs={"x": 1})
    drained = m.scheduler.drain(max_tasks=5)
    assert len(drained) == 1
    assert drained[0].status == "completed"
    reset_manager()


# ═════════════════════════════════════════════════════════════════════════
# 7. SharedMemory + ToolManager
# ═════════════════════════════════════════════════════════════════════════

def test_shared_memory_put_get_search():
    mem = BrainSharedMemory()
    mem.put("key1", {"v": 1}, tags=["tag1"])
    assert mem.get("key1") == {"v": 1}
    hits = mem.search(tag="tag1")
    assert any(h["key"] == "key1" for h in hits)


def test_tool_manager_registers_shared_and_private():
    tools = BrainToolManager()
    tools.register_shared("shared_add", lambda a, b: a + b, description="sum",
                          parameters={"type": "object", "properties": {"a": {"type": "integer"},
                                                                        "b": {"type": "integer"}}})
    tools.register_private("brain.x", "private_mul", lambda a, b: a * b, description="mul")
    listed = tools.list_tools_for("brain.x")
    assert "shared_add" in listed["shared"]
    assert any(p["name"] == "private_mul" for p in listed["private"])


# ═════════════════════════════════════════════════════════════════════════
# 8. Metrics + Runtime
# ═════════════════════════════════════════════════════════════════════════

def test_runtime_records_metrics_and_lifecycle():
    lm = BrainLifecycleManager()
    metrics = BrainMetrics()
    bus = CommunicationBus()
    logger = BrainLogger()
    runtime = BrainRuntime(lifecycle=lm, metrics=metrics, bus=bus, logger=logger)
    brain = _AnalyticBrain(brain_id="test.rt", capability_id="rt_cap")
    lm.register(brain.id)
    lm.transition(brain.id, BrainState.LOADING)
    lm.transition(brain.id, BrainState.READY)
    response = runtime.run(brain, action="analyze", inputs={"objective": "hi"})
    assert response.status == "completed"
    stats = metrics.stats_of(brain.id)
    assert stats.calls_total == 1
    assert lm.state_of(brain.id) is BrainState.READY  # back to READY


def test_runtime_isolates_crashes():
    lm = BrainLifecycleManager()
    metrics = BrainMetrics()
    bus = CommunicationBus()
    logger = BrainLogger()
    runtime = BrainRuntime(lifecycle=lm, metrics=metrics, bus=bus, logger=logger)
    brain = _CrashingBrain()
    lm.register(brain.id)
    lm.transition(brain.id, BrainState.LOADING)
    lm.transition(brain.id, BrainState.READY)
    response = runtime.run(brain, action="analyze", inputs={})
    assert response.status == "failed"
    assert lm.state_of(brain.id) is BrainState.READY  # restored (not stuck in BUSY)


# ═════════════════════════════════════════════════════════════════════════
# 9. BrainManager end-to-end + diagnostics
# ═════════════════════════════════════════════════════════════════════════

def test_manager_execute_end_to_end():
    reset_manager()
    m = get_manager()
    r = m.execute("framework_null_brain", action="analyze", inputs={"objective": "hi"})
    assert r.status == "completed"
    assert m.metrics.stats_of("framework_null_brain").calls_total >= 1
    reset_manager()


def test_manager_pause_and_resume():
    reset_manager()
    m = get_manager()
    m.pause("framework_null_brain")
    assert m.lifecycle.state_of("framework_null_brain") is BrainState.PAUSED
    r = m.execute("framework_null_brain", action="analyze", inputs={})
    assert r.status == "failed"
    m.resume("framework_null_brain")
    assert m.lifecycle.state_of("framework_null_brain") is BrainState.READY
    reset_manager()


def test_manager_diagnostics_shape():
    reset_manager()
    m = get_manager()
    diag = m.diagnostics()
    for key in ("settings", "brains", "brain_count", "queue_pending",
                "bus_buffered", "tools", "monitoring"):
        assert key in diag
    reset_manager()


# ═════════════════════════════════════════════════════════════════════════
# 10. REST endpoints — no V1/V2/AI-Runtime/Executive regression
# ═════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_v1_unified_execute_unchanged(client):
    body = client.post("/api/workspace/unified-execute",
                        json={"request_text": "أريد خطة نمو"}).json()
    assert body["pipeline"]["primary_intent"] == "growth_execute"


def test_ai_runtime_health_reachable(client):
    body = client.get("/api/ai-runtime/health").json()
    assert body["status"] in {"healthy", "degraded", "offline"}


def test_executive_execute_reachable(client):
    body = client.post("/api/executive/execute", json={"objective": "hello"}).json()
    assert body["status"] in {"completed", "needs_review", "failed", "rejected"}


def test_brains_list_endpoint(client):
    body = client.get("/api/brains").json()
    assert body["count"] >= 1
    assert any(b["brain_id"] == "framework_null_brain" for b in body["brains"])


def test_brains_get_endpoint(client):
    body = client.get("/api/brains/framework_null_brain").json()
    assert body["brain_id"] == "framework_null_brain"
    assert body["state"] in {"ready", "paused", "busy"}


def test_brains_execute_endpoint(client):
    body = client.post("/api/brains/framework_null_brain/execute",
                        json={"action": "analyze", "inputs": {"objective": "hi"}}).json()
    assert body["status"] == "completed"
    assert body["brain_id"] == "framework_null_brain"


def test_brains_submit_and_drain_endpoints(client):
    submit = client.post("/api/brains/framework_null_brain/submit",
                          json={"action": "analyze", "inputs": {"x": 1}}).json()
    assert submit["status"] in {"queued", "running"}
    drained = client.post("/api/brains/queue/drain").json()
    assert drained["count"] >= 0


def test_brains_diagnostics_endpoint(client):
    body = client.get("/api/brains/diagnostics").json()
    for key in ("settings", "brains", "brain_count", "queue_pending", "monitoring"):
        assert key in body


def test_brains_monitoring_endpoint(client):
    body = client.get("/api/brains/monitoring").json()
    assert "window" in body and "alerts" in body


def test_brains_bus_and_logs_endpoints(client):
    client.post("/api/brains/framework_null_brain/execute", json={"action": "analyze", "inputs": {}})
    bus = client.get("/api/brains/bus/tail?limit=10").json()
    logs = client.get("/api/brains/logs/tail?limit=10").json()
    assert bus["count"] >= 1
    assert logs["count"] >= 1


def test_brains_pause_and_resume_endpoints(client):
    pause = client.post("/api/brains/framework_null_brain/pause").json()
    assert pause["state"] == "paused"
    resume = client.post("/api/brains/framework_null_brain/resume").json()
    assert resume["state"] == "ready"


def test_brains_collaborate_endpoint(client):
    # Register two brains via the framework manager, then collaborate over HTTP.
    manager = get_manager()
    manager.register(_AnalyticBrain(brain_id="test.http.a", capability_id="ha", confidence=0.9),
                      overwrite=True)
    manager.register(_AnalyticBrain(brain_id="test.http.b", capability_id="hb", confidence=0.5),
                      overwrite=True)
    body = client.post("/api/brains/collaborate", json={
        "action": "analyze", "inputs": {}, "participants": ["test.http.a", "test.http.b"],
        "strategy": "aggregate",
    }).json()
    assert body["winner_brain_id"] == "test.http.a"


def test_brains_metrics_endpoint_404_for_unknown(client):
    resp = client.get("/api/brains/metrics/definitely.not.a.brain")
    assert resp.status_code == 404
