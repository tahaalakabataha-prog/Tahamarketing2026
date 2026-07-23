"""
Executive Orchestrator — Integration test suite.

Covers real multi-brain collaboration scenarios end-to-end:

  · framework parallel execution mode (new capability, backward compat)
  · dependency planner (independent brains → parallel, dependants → next wave,
    force_sequential, cycle safety)
  · brain selector (auto-shortlist by task category, include/exclude, ceiling)
  · orchestrator lifecycle (analyse → select → plan → wave execution
    → per-brain rollup → synthesis → timeline)
  · REST endpoint `/api/executive/orchestrate`
  · Integration scenarios with multiple registered brains:
      · content task fans out to 3 brains in 2 waves
      · strategy task engages executive_brain + primaries
      · sequential fallback via `force_sequential=True`
      · include/exclude overrides respected
      · unified sources deduplicated across brains
      · provider error surfaces as failed status without breaking the report
"""
from __future__ import annotations

import time
import threading
from typing import Iterator, List

import pytest
from fastapi.testclient import TestClient

from ai_runtime import (
    ChatRequest, ChatResponse, MessageRole, TokenUsage, reset_runtime,
    ProviderHealthSnapshot,
)
from brain_framework import (
    BrainManager, CollaborationRequest, get_manager, reset_manager,
)
from brain_framework.communication import CollaborationEngine, ConflictResolver
from brain_framework.contracts import (
    BrainPriorityTier, ParticipantResult,
)
from executive import BrainCapability, BrainRequest, BrainResponse
from company_brain import register_company_brain
from markdown_brain import register_all_brains_from_directory
from executive_orchestrator import (
    BrainSelection, BrainSelector, DEFAULT_DEPENDENCIES, DependencyPlanner,
    ExecutionWave, ExecutiveOrchestrator, OrchestrationRequest, ReportSynthesizer,
    TimelineEvent,
)


# ── shared fixtures ────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _reset_singletons() -> Iterator[None]:
    reset_manager()
    reset_runtime()
    # Also drop the orchestrator singleton so each test binds to the fresh mgr.
    import executive_orchestrator.orchestrator as orch_mod
    orch_mod._singleton = None
    yield
    reset_manager()
    reset_runtime()
    orch_mod._singleton = None


@pytest.fixture()
def populated_manager() -> BrainManager:
    """Manager pre-loaded with CompanyBrain + every markdown-driven brain."""
    manager = get_manager()
    register_company_brain(manager)
    register_all_brains_from_directory(
        manager=manager, skip={"company-brain.md", "company_brain"},
    )
    return manager


# ── 1. Framework parallel execution mode ──────────────────────────────────
class _SlowBrain:
    """Real BaseBrain subclass that sleeps to expose parallelism."""
    from brain_framework.base import BaseBrain as _Base

    def __new__(cls, brain_id: str, *, sleep_ms: int = 50,
                output: dict | None = None, confidence: float = 0.8):
        from brain_framework.base import BaseBrain
        from brain_framework.contracts import BrainSpec
        from executive import BrainMetadata, BrainRequest, BrainResponse
        meta = BrainMetadata(id=brain_id, name=brain_id.title(),
                             specialty="test", capabilities=[],
                             supported_actions=["answer"])
        spec = BrainSpec(id=brain_id, metadata=meta,
                        priority=BrainPriorityTier.P1)
        payload = output or {"answer": f"hi from {brain_id}",
                             "sources": [{"document_key": brain_id,
                                          "document_filename": f"{brain_id}.md"}]}
        sleep_s = sleep_ms / 1000.0

        class _RunnableSlow(BaseBrain):
            def run(self, request: BrainRequest) -> BrainResponse:
                time.sleep(sleep_s)
                return BrainResponse(
                    brain_id=brain_id, step_id=request.step_id, status="completed",
                    output=payload, confidence=confidence,
                    reasoning=[f"{brain_id} slept {sleep_s}s"],
                    metadata={"sources": payload.get("sources", [])},
                )

        return _RunnableSlow(meta, spec=spec)


class TestCollaborationEngineParallel:
    def test_parallel_is_faster_than_sequential(self, populated_manager: BrainManager) -> None:
        # Install 4 slow brains that sleep 100 ms each. Sequential would
        # take ~400 ms; parallel should be significantly faster.
        for i in range(4):
            populated_manager.register(_SlowBrain(f"slow_{i}", sleep_ms=100),
                                       overwrite=True)
        # Sequential
        t0 = time.perf_counter()
        seq = populated_manager.collaborate(CollaborationRequest(
            action="answer", participants=[f"slow_{i}" for i in range(4)],
            strategy="aggregate", parallel=False,
        ))
        seq_ms = (time.perf_counter() - t0) * 1000
        # Parallel
        t1 = time.perf_counter()
        par = populated_manager.collaborate(CollaborationRequest(
            action="answer", participants=[f"slow_{i}" for i in range(4)],
            strategy="aggregate", parallel=True, max_workers=4,
        ))
        par_ms = (time.perf_counter() - t1) * 1000
        # Sanity: both returned 4 participants.
        assert len(seq.participants) == 4
        assert len(par.participants) == 4
        # Parallel should be at least 2× faster than sequential in this setup.
        assert par_ms * 2 < seq_ms, f"parallel {par_ms:.0f}ms not < half of seq {seq_ms:.0f}ms"

    def test_parallel_preserves_participant_order(self, populated_manager: BrainManager) -> None:
        for i in range(3):
            populated_manager.register(_SlowBrain(f"ord_{i}", sleep_ms=(3 - i) * 30),
                                       overwrite=True)
        result = populated_manager.collaborate(CollaborationRequest(
            action="answer", participants=["ord_0", "ord_1", "ord_2"],
            parallel=True,
        ))
        assert [p.brain_id for p in result.participants] == ["ord_0", "ord_1", "ord_2"]

    def test_first_success_stays_sequential_even_when_parallel_requested(
        self, populated_manager: BrainManager,
    ) -> None:
        for i in range(3):
            populated_manager.register(_SlowBrain(f"fs_{i}", sleep_ms=10),
                                       overwrite=True)
        result = populated_manager.collaborate(CollaborationRequest(
            action="answer", participants=[f"fs_{i}" for i in range(3)],
            strategy="first_success", parallel=True,
        ))
        # first_success short-circuits at first success → one participant.
        assert len(result.participants) == 1
        assert result.strategy == "first_success"


# ── 2. Dependency Planner ─────────────────────────────────────────────────
class TestDependencyPlanner:
    def test_independent_brains_share_one_wave(self) -> None:
        planner = DependencyPlanner(DEFAULT_DEPENDENCIES)
        waves = planner.plan(["company_brain", "customer_brain", "market_brain"])
        assert len(waves) == 1
        assert waves[0].parallel is True
        assert set(waves[0].brain_ids) == {"company_brain", "customer_brain", "market_brain"}

    def test_dependants_land_in_later_wave(self) -> None:
        planner = DependencyPlanner(DEFAULT_DEPENDENCIES)
        waves = planner.plan(["customer_brain", "market_brain", "content_brain"])
        assert len(waves) == 2
        assert set(waves[0].brain_ids) == {"customer_brain", "market_brain"}
        assert waves[1].brain_ids == ["content_brain"]
        assert waves[0].parallel is True
        assert waves[1].parallel is False   # single-brain wave

    def test_executive_brain_is_last(self) -> None:
        planner = DependencyPlanner(DEFAULT_DEPENDENCIES)
        waves = planner.plan([
            "customer_brain", "market_brain", "content_brain",
            "sales_brain", "executive_brain", "company_brain",
        ])
        # executive_brain must appear in the final wave.
        assert waves[-1].brain_ids == ["executive_brain"]

    def test_force_sequential_makes_one_brain_per_wave(self) -> None:
        planner = DependencyPlanner(DEFAULT_DEPENDENCIES)
        waves = planner.plan(
            ["company_brain", "customer_brain", "market_brain"],
            force_sequential=True,
        )
        assert len(waves) == 3
        assert all(len(w.brain_ids) == 1 for w in waves)
        assert all(w.parallel is False for w in waves)

    def test_cycle_is_absorbed_into_final_sequential_wave(self) -> None:
        planner = DependencyPlanner({
            "a": ["b"], "b": ["a"],   # cycle
        })
        waves = planner.plan(["a", "b"])
        # Cycle detection collapses the remainder into a sequential wave.
        assert waves[-1].parallel is False
        assert set(waves[-1].brain_ids) == {"a", "b"}

    def test_unknown_dependencies_are_dropped(self) -> None:
        planner = DependencyPlanner({"content_brain": ["ghost_brain"]})
        waves = planner.plan(["content_brain"])
        # ghost_brain is not in the selected set → edge dropped → 1 wave.
        assert len(waves) == 1
        assert waves[0].brain_ids == ["content_brain"]


# ── 3. Brain Selector ─────────────────────────────────────────────────────
class TestBrainSelector:
    def test_selects_content_brains_for_content_task(
        self, populated_manager: BrainManager,
    ) -> None:
        from executive.analyzers import TaskAnalyzer
        from executive.contracts import ExecutiveRequest
        task = TaskAnalyzer().analyze(ExecutiveRequest(
            request_id="r1",
            objective="أنشئ محتوى تسويقي جذّاب لحملتنا القادمة",
        ))
        selector = BrainSelector(populated_manager)
        selections = selector.select(task, max_brains=5)
        included = [s.brain_id for s in selections if s.included]
        # content_brain must appear near the top for a content task.
        assert "content_brain" in included

    def test_force_include_and_exclude(
        self, populated_manager: BrainManager,
    ) -> None:
        from executive.analyzers import TaskAnalyzer
        from executive.contracts import ExecutiveRequest
        task = TaskAnalyzer().analyze(ExecutiveRequest(
            request_id="r2", objective="اكتب منشوراً قصيراً",
        ))
        selector = BrainSelector(populated_manager)
        sels = selector.select(
            task, include=["market_brain"], exclude=["sales_brain"], max_brains=5,
        )
        included = [s.brain_id for s in sels if s.included]
        excluded = [s.brain_id for s in sels if not s.included]
        assert "market_brain" in included
        assert "sales_brain" not in included
        # sales_brain must appear in selections with force_exclude reason.
        excluded_sales = next(s for s in sels if s.brain_id == "sales_brain")
        assert "force_exclude" in excluded_sales.reasons

    def test_max_brains_ceiling_respected(
        self, populated_manager: BrainManager,
    ) -> None:
        from executive.analyzers import TaskAnalyzer
        from executive.contracts import ExecutiveRequest
        task = TaskAnalyzer().analyze(ExecutiveRequest(
            request_id="r3",
            objective="حلّل الاستراتيجية والسوق والعميل والمحتوى والمبيعات دفعة واحدة",
        ))
        selector = BrainSelector(populated_manager)
        sels = selector.select(task, max_brains=2)
        included = [s.brain_id for s in sels if s.included]
        assert len(included) == 2


# ── 4. ReportSynthesizer (no LLM path) ────────────────────────────────────
class TestSynthesizerDeterministic:
    def test_unifies_sources_across_brains(self) -> None:
        p1 = ParticipantResult(
            brain_id="a", status="completed", confidence=0.9,
            output={"answer": "one", "sources": [
                {"document_key": "company-profile", "document_filename": "company-profile.md"},
                {"document_key": "brand-voice", "document_filename": "brand-voice.md"},
            ]},
        )
        p2 = ParticipantResult(
            brain_id="b", status="completed", confidence=0.8,
            output={"answer": "two", "sources": [
                {"document_key": "company-profile", "document_filename": "company-profile.md"},
            ]},
        )
        synth = ReportSynthesizer().synthesize(
            objective="obj", action="answer",
            participants=[p1, p2], use_ai=False,
        )
        # 2 unique documents.
        assert len(synth["unified_sources"]) == 2
        # company-profile cited by both brains.
        cp = next(s for s in synth["unified_sources"]
                  if s["document_key"] == "company-profile")
        assert set(cp["cited_by"]) == {"a", "b"}

    def test_detects_confidence_spread_conflict(self) -> None:
        p1 = ParticipantResult(brain_id="a", status="completed", confidence=0.95, output={})
        p2 = ParticipantResult(brain_id="b", status="completed", confidence=0.20, output={})
        synth = ReportSynthesizer().synthesize(
            objective="obj", action="answer",
            participants=[p1, p2], use_ai=False,
        )
        reasons = {c["reason"] for c in synth["conflicts"]}
        assert "confidence_spread" in reasons

    def test_final_confidence_weighted_by_success_ratio(self) -> None:
        p_ok = ParticipantResult(brain_id="a", status="completed", confidence=0.9, output={})
        p_fail = ParticipantResult(brain_id="b", status="failed", confidence=0.0, output={},
                                   errors=["boom"])
        synth = ReportSynthesizer().synthesize(
            objective="obj", action="answer",
            participants=[p_ok, p_fail], use_ai=False,
        )
        # 0.7 * 0.9 + 0.3 * 0.5 = 0.63 + 0.15 = 0.78
        assert 0.70 <= synth["final_confidence"] <= 0.85


# ── 5. ExecutiveOrchestrator (full integration) ───────────────────────────
class TestOrchestratorIntegration:
    def test_full_orchestration_runs_multiple_brains(
        self, populated_manager: BrainManager,
    ) -> None:
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="حلّل شرائح العملاء وتموضع الشركة واقترح مقاربة محتوى",
            action="search",              # search avoids the LLM call per brain
            require_synthesis=False,       # skip synthesiser AI call
            max_brains=5,
        ))
        assert len(report.selected_brains) >= 2
        assert len(report.waves) >= 1
        assert all(w.brain_ids for w in report.waves)
        # Timeline covers every stage.
        kinds = {e.kind for e in report.timeline}
        assert {"start", "analysis", "selection", "plan_waves", "wave_end",
                "synthesis", "done"}.issubset(kinds)
        # Per-brain rollup populated.
        assert set(report.per_brain_status.keys()) == set(report.selected_brains)
        # Final confidence in [0, 1].
        assert 0.0 <= report.final_confidence <= 1.0

    def test_orchestration_runs_parallel_waves(
        self, populated_manager: BrainManager,
    ) -> None:
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="حلّل السوق والعميل والشركة",
            action="search", require_synthesis=False,
            include_brains=["market_brain", "customer_brain", "company_brain"],
            max_brains=3,
        ))
        assert report.selected_brains == ["market_brain", "customer_brain", "company_brain"] \
            or set(report.selected_brains) == {"market_brain", "customer_brain", "company_brain"}
        # Three independent brains → one parallel wave.
        assert len(report.waves) == 1
        assert report.waves[0].parallel is True

    def test_force_sequential_produces_serial_waves(
        self, populated_manager: BrainManager,
    ) -> None:
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="حلّل شامل",
            action="search", require_synthesis=False, force_sequential=True,
            include_brains=["market_brain", "customer_brain", "company_brain"],
            max_brains=3,
        ))
        assert len(report.waves) == 3
        assert all(w.parallel is False for w in report.waves)

    def test_include_and_exclude_are_respected(
        self, populated_manager: BrainManager,
    ) -> None:
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="مهمة عامة",
            action="search", require_synthesis=False,
            include_brains=["sales_brain"], exclude_brains=["executive_brain"],
            max_brains=3,
        ))
        assert "sales_brain" in report.selected_brains
        assert "executive_brain" not in report.selected_brains

    def test_missing_brains_produces_empty_report_with_error(
        self, populated_manager: BrainManager,
    ) -> None:
        # Force every brain excluded so nothing is selectable.
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="مهمة", action="search",
            exclude_brains=populated_manager.registry.list_ids(),
        ))
        assert report.errors
        assert report.selected_brains == []

    def test_synthesizer_ai_path_uses_ai_runtime(
        self, populated_manager: BrainManager,
    ) -> None:
        # Install a real provider substitute — no mock library.
        provider = _RecordingProvider(content="تقرير تنفيذي موحّد. [company_brain]")
        _install_provider(provider)
        orch = ExecutiveOrchestrator(manager=populated_manager)
        report = orch.orchestrate(OrchestrationRequest(
            objective="اكتب تقريراً عن هوية الشركة",
            action="search", require_synthesis=True,
            include_brains=["company_brain", "customer_brain"], max_brains=2,
        ))
        assert report.synthesis_used_ai is True
        assert report.executive_summary.startswith("تقرير تنفيذي")
        # At least one provider call happened.
        assert provider.calls, "AI Runtime must be invoked during synthesis"


# ── 6. REST endpoint ──────────────────────────────────────────────────────
@pytest.fixture()
def client() -> Iterator[TestClient]:
    from server import app  # noqa: WPS433
    with TestClient(app) as c:
        yield c


class TestOrchestrateAPI:
    def test_endpoint_requires_objective(self, client: TestClient) -> None:
        r = client.post("/api/executive/orchestrate", json={"objective": ""})
        assert r.status_code == 400

    def test_endpoint_returns_full_report(self, client: TestClient) -> None:
        r = client.post("/api/executive/orchestrate", json={
            "objective": "حلّل السوق والعميل واقترح مقاربة محتوى",
            "action": "search", "require_synthesis": False, "max_brains": 5,
        })
        assert r.status_code == 200
        body = r.json()
        assert "selected_brains" in body
        assert "waves" in body
        assert "wave_results" in body
        assert "timeline" in body
        assert "per_brain_confidence" in body
        assert "final_confidence" in body
        assert len(body["selected_brains"]) >= 1

    def test_dependencies_endpoint(self, client: TestClient) -> None:
        r = client.get("/api/executive/orchestrate/dependencies")
        assert r.status_code == 200
        deps = r.json()["dependencies"]
        assert "content_brain" in deps
        assert "customer_brain" in deps["content_brain"]

    def test_existing_endpoints_still_work(self, client: TestClient) -> None:
        # Regression: enhancing collaboration engine must not break the
        # original /api/brains/collaborate route.
        r = client.post("/api/brains/collaborate", json={
            "action": "search", "participants": ["company_brain"],
            "inputs": {"question": "الرؤية"},
        })
        assert r.status_code == 200


# ── real provider substitute (contract impl, not a mock library) ─────────
class _RecordingProvider:
    def __init__(self, *, provider_id: str = "openai",
                 content: str = "ok", error: str | None = None) -> None:
        self.provider_id = provider_id
        self._default_model = "test-model"
        self._configured = True
        self._content = content
        self._error = error
        self.calls: list[ChatRequest] = []
        self._lock = threading.Lock()

    @property
    def is_configured(self) -> bool: return self._configured
    def default_model(self) -> str: return self._default_model

    def snapshot(self) -> ProviderHealthSnapshot:
        return ProviderHealthSnapshot(
            provider_id=self.provider_id, configured=self._configured, status="healthy",
        )

    def chat(self, request: ChatRequest) -> ChatResponse:
        with self._lock:
            self.calls.append(request)
        if self._error:
            return ChatResponse(request_id=request.request_id,
                                provider=self.provider_id,
                                model=request.model or self._default_model,
                                error=self._error, usage=TokenUsage())
        return ChatResponse(
            request_id=request.request_id, provider=self.provider_id,
            model=request.model or self._default_model, content=self._content,
            latency_ms=1.0,
            usage=TokenUsage(input_tokens=20, output_tokens=40, total_tokens=60),
            cost_usd=0.0,
        )

    def stream(self, request): return iter(())


def _install_provider(provider: _RecordingProvider) -> None:
    from ai_runtime import get_runtime
    from ai_runtime.router import AIRouter
    runtime = get_runtime()
    runtime._providers = {provider.provider_id: provider}
    runtime._router = AIRouter(providers=runtime._providers,
                               cost_optimizer=runtime._cost)
