"""
Provider Runtime & Orchestration — unit tests for Epic 3.

Every test is fully offline. No SDK, no network, no API key. The suite
proves:
  · Registry / Selector / Router work in isolation.
  · Fallback + Retry + Rate limiting interact correctly.
  · Health manager aggregates correctly.
  · Cost + priority + health-aware routing pick the right provider.
  · Task Engine (Epic 1) & Capability Runtime (Epic 2) tests still pass
    (verified by running the full suite).
  · Adding a new provider requires exactly one subclass + one register call.
"""
from __future__ import annotations

from typing import Any, Dict

import pytest

from providers import (
    BaseProvider,
    MockClaudeProvider,
    MockGeminiProvider,
    MockLocalProvider,
    MockOpenAIProvider,
    MockOpenRouterProvider,
    ProviderCapabilityKind,
    ProviderFallbackManager,
    ProviderHealthManager,
    ProviderMetadata,
    ProviderRateLimiter,
    ProviderRegistry,
    ProviderRequest,
    ProviderResponse,
    ProviderRetryPolicy,
    ProviderRouter,
    ProviderSelector,
    ProviderStatus,
    RoutingStrategy,
    build_default_mock_provider_registry,
)
from providers.contracts import PricingSpec


# ── helpers ──────────────────────────────────────────────────────────────────
def _pool() -> ProviderRegistry:
    return build_default_mock_provider_registry()


def _basic_llm_request(**overrides: Any) -> ProviderRequest:
    return ProviderRequest(capability=ProviderCapabilityKind.LLM, payload={"prompt": "hi"}, **overrides)


# ── Registry ─────────────────────────────────────────────────────────────────
def test_registry_registers_all_five_default_mocks():
    registry = _pool()
    ids = {p.id for p in registry.list()}
    assert ids == {"mock.openai", "mock.gemini", "mock.claude", "mock.openrouter", "mock.local"}


def test_registry_rejects_duplicate():
    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider())
    with pytest.raises(ValueError):
        registry.register(MockOpenAIProvider())


def test_registry_by_capability_matches_supported_only():
    registry = _pool()
    audio_capable = registry.by_capability(ProviderCapabilityKind.AUDIO)
    # only OpenAI in the mocks supports audio
    assert {p.id for p in audio_capable} == {"mock.openai"}


def test_registry_by_status_filters():
    registry = _pool()
    registry.get("mock.gemini").set_status(ProviderStatus.OFFLINE)  # type: ignore[union-attr]
    offline = registry.by_status(ProviderStatus.OFFLINE)
    assert [p.id for p in offline] == ["mock.gemini"]


def test_registry_summary_counts_statuses():
    registry = _pool()
    registry.get("mock.claude").set_status(ProviderStatus.DEGRADED)  # type: ignore[union-attr]
    summary = registry.summary()
    assert summary["total"] == 5
    assert summary["healthy"] == 4
    assert summary["degraded"] == 1


# ── Mock providers ──────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "provider_cls,expected_provider_name",
    [
        (MockOpenAIProvider, "openai"),
        (MockGeminiProvider, "gemini"),
        (MockClaudeProvider, "claude"),
        (MockOpenRouterProvider, "openrouter"),
        (MockLocalProvider, "local"),
    ],
)
def test_each_mock_provider_executes_llm_prompt(provider_cls, expected_provider_name):
    provider: BaseProvider = provider_cls()
    response = provider.execute(_basic_llm_request())
    assert response.status is ProviderStatus.HEALTHY
    assert response.provider == expected_provider_name
    assert "text" in response.output
    assert response.input_tokens > 0
    assert response.latency_ms >= 0.0


def test_base_provider_offline_short_circuits():
    provider = MockOpenAIProvider()
    provider.set_status(ProviderStatus.OFFLINE)
    response = provider.execute(_basic_llm_request())
    assert response.status is ProviderStatus.OFFLINE
    assert "offline" in (response.error or "")


def test_base_provider_rejects_unsupported_capability():
    provider = MockLocalProvider()  # supports LLM + EMBEDDING only
    request = ProviderRequest(capability=ProviderCapabilityKind.IMAGE, payload={"prompt": "x"})
    response = provider.execute(request)
    assert response.status is ProviderStatus.DEGRADED
    assert "does not support" in (response.error or "")


def test_base_provider_wraps_exceptions():
    class ExplodingProvider(BaseProvider):
        def _execute(self, request):  # type: ignore[override]
            raise RuntimeError("boom")

    provider = ExplodingProvider(ProviderMetadata(
        id="explode", provider="explode",
        supported_capabilities=[ProviderCapabilityKind.LLM],
    ))
    response = provider.execute(_basic_llm_request())
    assert response.status is ProviderStatus.DEGRADED
    assert response.error == "boom"


def test_base_provider_computes_cost_from_pricing_and_tokens():
    provider = MockOpenAIProvider()
    response = provider.execute(_basic_llm_request(payload={"prompt": "a b c d e f g h i j"}))
    # 10 input tokens @ 0.005/1k + 16 output tokens @ 0.015/1k
    expected = (10 / 1000) * 0.005 + (16 / 1000) * 0.015
    assert abs(response.cost - round(expected, 6)) < 1e-6


# ── Selector ─────────────────────────────────────────────────────────────────
def test_selector_priority_orders_by_priority_field():
    selector = ProviderSelector(_pool())
    ranked = selector.candidates(_basic_llm_request(), strategy=RoutingStrategy.PRIORITY)
    priorities = [p.metadata.priority for p in ranked]
    assert priorities == sorted(priorities)
    # OpenAI has priority=10 → first
    assert ranked[0].id == "mock.openai"


def test_selector_lowest_cost_orders_by_pricing():
    selector = ProviderSelector(_pool())
    ranked = selector.candidates(_basic_llm_request(), strategy=RoutingStrategy.LOWEST_COST)
    # Local pricing = 0 → wins.
    assert ranked[0].id == "mock.local"


def test_selector_health_aware_puts_healthy_first():
    registry = _pool()
    registry.get("mock.openai").set_status(ProviderStatus.DEGRADED)  # type: ignore[union-attr]
    selector = ProviderSelector(registry)
    ranked = selector.candidates(_basic_llm_request(), strategy=RoutingStrategy.HEALTH_AWARE)
    # OpenAI has best priority but is degraded → should not be first.
    assert ranked[0].id != "mock.openai"


def test_selector_explicit_provider_id_wins():
    selector = ProviderSelector(_pool())
    request = _basic_llm_request(provider_id="mock.claude")
    ranked = selector.candidates(request)
    assert ranked and ranked[0].id == "mock.claude"


def test_selector_capability_matching_excludes_incompatible():
    selector = ProviderSelector(_pool())
    ranked = selector.candidates(
        ProviderRequest(capability=ProviderCapabilityKind.AUDIO, payload={"audio_ref": "x"}),
        strategy=RoutingStrategy.PRIORITY,
    )
    assert [p.id for p in ranked] == ["mock.openai"]


def test_selector_returns_empty_when_no_matches():
    selector = ProviderSelector(ProviderRegistry())
    assert selector.candidates(_basic_llm_request()) == []


# ── Retry policy ─────────────────────────────────────────────────────────────
def test_retry_policy_stops_on_max_attempts():
    policy = ProviderRetryPolicy(max_attempts=2)
    assert policy.should_retry(1, ProviderResponse(
        request_id="r", provider_id="p", provider="x", status=ProviderStatus.OFFLINE,
    ))
    assert not policy.should_retry(2, ProviderResponse(
        request_id="r", provider_id="p", provider="x", status=ProviderStatus.OFFLINE,
    ))


def test_retry_policy_backoff_grows_and_caps():
    policy = ProviderRetryPolicy(initial_backoff_ms=100, backoff_multiplier=2, max_backoff_ms=500)
    assert policy.backoff_ms(1) == 100
    assert policy.backoff_ms(2) == 200
    assert policy.backoff_ms(3) == 400
    assert policy.backoff_ms(10) == 500  # capped


def test_retry_policy_uses_injected_sleeper():
    calls = []
    policy = ProviderRetryPolicy(initial_backoff_ms=1, sleeper=lambda s: calls.append(s))
    policy.wait(1)
    assert calls  # sleeper called instead of time.sleep


# ── Rate limiter ────────────────────────────────────────────────────────────
def test_rate_limiter_allows_within_limit_and_blocks_above():
    ticks = iter([0.0, 0.001, 0.002, 0.003])
    limiter = ProviderRateLimiter(clock=lambda: next(ticks))
    # limit = 2/s
    assert limiter.check("p", max_rps=2.0).allowed is True
    limiter.register("p")
    assert limiter.check("p", max_rps=2.0).allowed is True
    limiter.register("p")
    decision = limiter.check("p", max_rps=2.0)
    assert decision.allowed is False
    assert decision.retry_after_ms >= 0


def test_rate_limiter_zero_limit_always_allowed():
    limiter = ProviderRateLimiter()
    assert limiter.check("p", max_rps=0).allowed is True


def test_rate_limiter_override_wins_over_metadata():
    limiter = ProviderRateLimiter(clock=lambda: 0.0)
    limiter.configure("p", 1.0)
    limiter.register("p")
    assert limiter.check("p", max_rps=100.0).allowed is False


# ── Fallback manager ────────────────────────────────────────────────────────
def test_fallback_manager_stops_on_first_success():
    a = MockOpenAIProvider()
    b = MockGeminiProvider()
    manager = ProviderFallbackManager()

    def executor(provider, request):
        return provider.execute(request)

    outcome = manager.run([a, b], _basic_llm_request(), executor)
    assert outcome.response.provider == "openai"
    assert outcome.attempts == ["mock.openai"]


def test_fallback_manager_advances_past_offline_and_failures():
    a = MockOpenAIProvider()
    a.set_status(ProviderStatus.OFFLINE)
    b = MockClaudeProvider()  # healthy
    manager = ProviderFallbackManager()

    def executor(provider, request):
        return provider.execute(request)

    outcome = manager.run([a, b], _basic_llm_request(), executor)
    assert outcome.response.provider == "claude"
    assert outcome.attempts == ["mock.openai", "mock.claude"]


def test_fallback_manager_returns_last_response_when_all_fail():
    a = MockOpenAIProvider(); a.set_status(ProviderStatus.OFFLINE)
    b = MockClaudeProvider(); b.set_status(ProviderStatus.OFFLINE)
    manager = ProviderFallbackManager()

    def executor(provider, request):
        return provider.execute(request)

    outcome = manager.run([a, b], _basic_llm_request(), executor)
    assert outcome.response.status is ProviderStatus.OFFLINE


def test_fallback_manager_requires_non_empty_candidates():
    manager = ProviderFallbackManager()
    with pytest.raises(ValueError):
        manager.run([], _basic_llm_request(), lambda p, r: None)  # type: ignore[return-value]


# ── Health manager ──────────────────────────────────────────────────────────
def test_health_manager_check_all_returns_report_per_provider():
    registry = _pool()
    manager = ProviderHealthManager(registry)
    reports = manager.check_all()
    assert len(reports) == 5
    assert {r.provider for r in reports} == {"openai", "gemini", "claude", "openrouter", "local"}


def test_health_manager_aggregate_rolls_up_statuses():
    registry = _pool()
    registry.get("mock.gemini").set_status(ProviderStatus.OFFLINE)  # type: ignore[union-attr]
    registry.get("mock.claude").set_status(ProviderStatus.DEGRADED)  # type: ignore[union-attr]
    manager = ProviderHealthManager(registry)
    report = manager.aggregate()
    assert report.total == 5
    assert report.healthy == 3
    assert report.degraded == 1
    assert report.offline == 1
    assert report.status is ProviderStatus.DEGRADED


def test_health_manager_can_mark_offline_and_healthy():
    registry = _pool()
    manager = ProviderHealthManager(registry)
    manager.mark_offline("mock.openai")
    assert registry.get("mock.openai").status is ProviderStatus.OFFLINE  # type: ignore[union-attr]
    manager.mark_healthy("mock.openai")
    assert registry.get("mock.openai").status is ProviderStatus.HEALTHY  # type: ignore[union-attr]


# ── Router end-to-end ───────────────────────────────────────────────────────
def test_router_routes_to_first_healthy_provider():
    registry = _pool()
    router = ProviderRouter(registry, default_strategy=RoutingStrategy.PRIORITY)
    result = router.route(_basic_llm_request())
    assert result.response.status is ProviderStatus.HEALTHY
    assert result.response.provider == "openai"  # priority winner
    assert result.attempts == ["mock.openai"]


def test_router_falls_back_when_top_choice_is_offline():
    registry = _pool()
    registry.get("mock.openai").set_status(ProviderStatus.OFFLINE)  # type: ignore[union-attr]
    router = ProviderRouter(registry, default_strategy=RoutingStrategy.PRIORITY)
    result = router.route(_basic_llm_request())
    assert result.response.status is ProviderStatus.HEALTHY
    assert result.attempts[0] == "mock.openai"
    assert result.attempts[-1] != "mock.openai"


def test_router_cost_based_prefers_cheapest():
    registry = _pool()
    router = ProviderRouter(registry, default_strategy=RoutingStrategy.LOWEST_COST)
    result = router.route(_basic_llm_request())
    assert result.response.provider == "local"


def test_router_health_aware_avoids_degraded():
    registry = _pool()
    # Make the cheapest option (local) DEGRADED — health-aware should skip it first.
    registry.get("mock.local").set_status(ProviderStatus.DEGRADED)  # type: ignore[union-attr]
    router = ProviderRouter(registry, default_strategy=RoutingStrategy.HEALTH_AWARE)
    result = router.route(_basic_llm_request())
    assert result.response.provider != "local"
    assert result.response.status is ProviderStatus.HEALTHY


def test_router_retries_transient_failures_with_retry_policy():
    registry = ProviderRegistry()

    class FlakyProvider(BaseProvider):
        def __init__(self):
            super().__init__(ProviderMetadata(
                id="flaky", provider="flaky",
                supported_capabilities=[ProviderCapabilityKind.LLM],
                max_rps=100.0,
            ))
            self._attempts = 0

        def _execute(self, request):  # type: ignore[override]
            self._attempts += 1
            if self._attempts < 2:
                raise RuntimeError("transient")
            return {"text": "ok", "_input_tokens": 1, "_output_tokens": 1}

    flaky = FlakyProvider()
    registry.register(flaky)
    # retry once on DEGRADED
    policy = ProviderRetryPolicy(max_attempts=3, initial_backoff_ms=0, retry_on_degraded=True, sleeper=lambda s: None)
    router = ProviderRouter(registry, retry_policy=policy)
    result = router.route(_basic_llm_request())
    assert result.response.status is ProviderStatus.HEALTHY
    assert result.retries_per_provider.get("flaky") == 1  # 1 retry after 1st failure


def test_router_returns_error_when_no_candidates():
    router = ProviderRouter(ProviderRegistry())
    result = router.route(_basic_llm_request())
    assert result.response.status is ProviderStatus.OFFLINE
    assert result.attempts == []


def test_router_rate_limit_blocks_and_falls_back():
    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider())
    registry.register(MockClaudeProvider())
    # Very aggressive limit only for OpenAI — force the router to fall back.
    limiter = ProviderRateLimiter(clock=lambda: 0.0)
    limiter.configure("mock.openai", 0.5)   # < 1/s
    limiter.register("mock.openai")
    router = ProviderRouter(
        registry,
        rate_limiter=limiter,
        default_strategy=RoutingStrategy.PRIORITY,
    )
    result = router.route(_basic_llm_request())
    assert result.response.provider != "openai"


def test_router_summary_returns_registry_and_health():
    registry = _pool()
    router = ProviderRouter(registry)
    summary = router.summary()
    assert summary["registry"]["total"] == 5
    assert summary["default_strategy"] == "health_aware"
    assert "aggregate_health" in summary


# ── Full Integration & Future readiness ─────────────────────────────────────
def test_new_provider_addition_requires_only_subclass_and_register():
    """Prove that adding a brand new provider needs zero engine changes."""

    class MockFutureProvider(BaseProvider):
        def __init__(self):
            super().__init__(ProviderMetadata(
                id="mock.future",
                provider="future",
                models=["future-1"],
                supported_capabilities=[ProviderCapabilityKind.LLM],
                pricing=PricingSpec(per_1k_input_tokens=0.001),
                priority=5, max_rps=50.0,
            ))

        def _execute(self, request):  # type: ignore[override]
            return {"text": "future-response", "_input_tokens": 2, "_output_tokens": 4}

    registry = _pool()
    registry.register(MockFutureProvider())
    router = ProviderRouter(registry, default_strategy=RoutingStrategy.PRIORITY)
    result = router.route(_basic_llm_request())
    # priority=5 beats OpenAI's priority=10
    assert result.response.provider == "future"


def test_epic1_and_epic2_public_surface_unchanged():
    """Provider layer must not perturb Task Engine / Capability Runtime."""
    from task_engine import TaskEngine, TaskRequest, TaskStatus
    engine = TaskEngine()
    result = engine.execute(TaskRequest(task_id="customer_analysis", input={"customer_description": "x"}))
    assert result.status is TaskStatus.COMPLETED
