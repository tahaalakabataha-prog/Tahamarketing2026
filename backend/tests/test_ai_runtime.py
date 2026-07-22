"""
AI Runtime — comprehensive test suite (Marketing OS).

Covers every subsystem: contracts, config, catalog, cache, retry, JSON
validation, cost optimizer, prompt manager, context manager, tool
registry, router (with failover), monitoring, logs, providers (via
SDK-layer patching — no in-runtime mocks), and the REST endpoints.

Every test that requires a provider call patches the SDK layer directly.
This keeps the test suite hermetic without introducing any "runtime mock"
that would violate the production contract.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import ai_runtime
from ai_runtime import (
    ChatRequest,
    ChatResponse,
    ContextManager,
    ConversationContext,
    CostOptimizer,
    Message,
    MessageRole,
    PromptRegistry,
    PromptTemplate,
    ResponseCache,
    RetryPolicy,
    ToolCall,
    ToolDefinition,
    ToolParameter,
    ToolRegistry,
    TokenUsage,
    build_default_registry,
    compute_cache_key,
    compute_cost_usd,
    extract_json,
    get_runtime,
    get_settings,
    get_spec,
    is_transient,
    list_models,
    reset_runtime,
    validate_against_schema,
)
from ai_runtime.providers import (
    AnthropicProvider,
    GeminiProvider,
    OpenAIProvider,
    OpenRouterProvider,
    _openai_messages,
    _openai_style_tools,
    _split_system,
)
from ai_runtime.config import ProviderCredentials
from ai_runtime.router import AIRouter
from ai_runtime.runtime import BudgetExceededError
from server import app


# ═════════════════════════════════════════════════════════════════════════
# 1. Contracts & Config
# ═════════════════════════════════════════════════════════════════════════

def test_settings_defaults_are_sane():
    settings = get_settings()
    assert settings.default_provider in {"openai", "anthropic", "gemini", "openrouter"}
    assert "openai" in settings.fallback_order
    assert settings.retry_attempts >= 1
    assert settings.daily_cost_budget_usd > 0
    assert settings.max_output_tokens > 0


def test_provider_credentials_is_configured_only_when_key_set():
    assert ProviderCredentials("x", api_key=None).is_configured is False
    assert ProviderCredentials("x", api_key="sk-...").is_configured is True


def test_message_and_chat_request_defaults():
    request = ChatRequest(messages=[Message(role=MessageRole.USER, content="hi")])
    assert request.request_id
    assert request.stream is False
    assert request.messages[0].role is MessageRole.USER


# ═════════════════════════════════════════════════════════════════════════
# 2. Model catalog & cost
# ═════════════════════════════════════════════════════════════════════════

def test_catalog_covers_four_providers():
    providers = {spec.provider for spec in list_models()}
    assert providers == {"openai", "anthropic", "gemini", "openrouter"}


def test_cost_computation_is_deterministic():
    cost = compute_cost_usd("openai", "gpt-4o-mini", 1_000_000, 1_000_000)
    spec = get_spec("openai", "gpt-4o-mini")
    assert cost == pytest.approx(spec.price_input_per_1m + spec.price_output_per_1m, rel=1e-6)


def test_cost_returns_zero_for_unknown_model():
    assert compute_cost_usd("mystery", "unknown-9000", 100, 100) == 0.0


# ═════════════════════════════════════════════════════════════════════════
# 3. Cache
# ═════════════════════════════════════════════════════════════════════════

def _sample_request(**overrides) -> ChatRequest:
    base = dict(
        messages=[Message(role=MessageRole.USER, content="ping")],
        provider="openai", model="gpt-4o-mini",
    )
    base.update(overrides)
    return ChatRequest(**base)


def _sample_response(request: ChatRequest, **overrides) -> ChatResponse:
    base = dict(
        request_id=request.request_id, provider="openai", model="gpt-4o-mini",
        content="pong", usage=TokenUsage(input_tokens=3, output_tokens=1, total_tokens=4),
    )
    base.update(overrides)
    return ChatResponse(**base)


def test_cache_key_stable_across_identical_requests():
    req_a = _sample_request()
    req_b = _sample_request()
    assert compute_cache_key(req_a) == compute_cache_key(req_b)


def test_cache_hit_miss_and_ttl():
    cache = ResponseCache(max_entries=4, ttl_seconds=60, enabled=True)
    request = _sample_request()
    assert cache.get(request) is None
    cache.put(request, _sample_response(request))
    hit = cache.get(request)
    assert hit is not None and hit.cached is True
    stats = cache.stats()
    assert stats["hits"] == 1 and stats["misses"] == 1


def test_cache_bypass_via_flag():
    cache = ResponseCache(enabled=True)
    request = _sample_request()
    cache.put(request, _sample_response(request))
    bypass = _sample_request(bypass_cache=True)
    assert cache.get(bypass) is None


def test_cache_never_stores_errors():
    cache = ResponseCache()
    request = _sample_request()
    cache.put(request, _sample_response(request, error="boom"))
    assert cache.get(request) is None


def test_cache_lru_eviction():
    cache = ResponseCache(max_entries=2)
    for i in range(4):
        req = _sample_request(messages=[Message(role=MessageRole.USER, content=f"m{i}")])
        cache.put(req, _sample_response(req))
    assert cache.stats()["entries"] == 2


# ═════════════════════════════════════════════════════════════════════════
# 4. Retry
# ═════════════════════════════════════════════════════════════════════════

def test_retry_policy_backoff_bounded():
    policy = RetryPolicy(attempts=5, backoff_base=0.5, backoff_max=2.0, jitter=0.0)
    assert policy.next_delay(1) == 0.5
    assert policy.next_delay(2) == 1.0
    assert policy.next_delay(3) == 2.0
    assert policy.next_delay(10) == 2.0


def test_transient_error_detection():
    assert is_transient("HTTP 429 rate_limit exceeded") is True
    assert is_transient("500 Internal Server Error") is True
    assert is_transient("connection reset by peer") is True
    assert is_transient("invalid_api_key") is False


# ═════════════════════════════════════════════════════════════════════════
# 5. JSON validation & structured output
# ═════════════════════════════════════════════════════════════════════════

def test_extract_json_from_pure_json():
    assert extract_json('{"a": 1, "b": [2, 3]}') == {"a": 1, "b": [2, 3]}


def test_extract_json_from_wrapped_text():
    text = 'Here is your response:\n```json\n{"ok": true}\n```\nDone.'
    assert extract_json(text) == {"ok": True}


def test_extract_json_returns_none_when_absent():
    assert extract_json("no json here") is None


def test_schema_validation_success_and_failure():
    schema = {
        "type": "object",
        "required": ["name", "age"],
        "properties": {
            "name": {"type": "string"},
            "age": {"type": "integer"},
            "tags": {"type": "array", "items": {"type": "string"}},
        },
    }
    ok, errors = validate_against_schema({"name": "Ali", "age": 30, "tags": ["x"]}, schema)
    assert ok and errors == []
    ok, errors = validate_against_schema({"name": "Ali"}, schema)
    assert not ok and any("missing required" in e for e in errors)
    ok, errors = validate_against_schema({"name": "Ali", "age": "thirty"}, schema)
    assert not ok


# ═════════════════════════════════════════════════════════════════════════
# 6. Cost optimizer
# ═════════════════════════════════════════════════════════════════════════

def test_cost_optimizer_picks_cheapest_eligible():
    optimizer = CostOptimizer()
    request = _sample_request(messages=[Message(role=MessageRole.USER, content="x" * 400)])
    result = optimizer.choose_cheapest(request, ["openai", "gemini", "anthropic"])
    assert result is not None
    all_estimates = [
        optimizer.estimate(spec.provider, spec.model, request)
        for spec in list_models()
        if spec.provider in {"openai", "gemini", "anthropic"}
    ]
    cheapest = min(all_estimates, key=lambda e: e.estimated_cost_usd)
    assert result.estimated_cost_usd == cheapest.estimated_cost_usd


def test_cost_optimizer_respects_tools_requirement():
    optimizer = CostOptimizer()
    request = _sample_request(tools=[ToolDefinition(name="t", description="d")])
    result = optimizer.choose_cheapest(request, ["openai"])
    assert result is not None
    spec = get_spec(result.provider, result.model)
    assert spec.supports_tools is True


# ═════════════════════════════════════════════════════════════════════════
# 7. Prompt manager & registry
# ═════════════════════════════════════════════════════════════════════════

def test_prompt_registry_seeded_with_marketing_templates():
    reg = build_default_registry()
    names = {t.name for t in reg.list_all()}
    assert "marketing.customer_analysis" in names
    assert "marketing.market_analysis" in names
    assert "marketing.strategy_synthesis" in names


def test_prompt_render_substitutes_variables_and_lists():
    tpl = PromptTemplate(
        name="t", system="You are {role}.", user="Client: {name}. Needs: {needs}.",
        variables=["role", "name", "needs"],
    )
    reg = PromptRegistry()
    reg.register(tpl)
    from ai_runtime.prompts import PromptManager
    messages = PromptManager().render(reg.get("t"), {"role": "analyst", "name": "Ali", "needs": ["logo", "ads"]})
    assert messages[0].role is MessageRole.SYSTEM
    assert "analyst" in messages[0].content
    assert "logo, ads" in messages[1].content


def test_prompt_render_missing_variable_raises():
    tpl = PromptTemplate(name="x", system="", user="Hello {who}", variables=["who"])
    from ai_runtime.prompts import PromptManager, PromptTemplateError
    with pytest.raises(PromptTemplateError):
        PromptManager().render(tpl, {})


# ═════════════════════════════════════════════════════════════════════════
# 8. Context manager: conversation + memory
# ═════════════════════════════════════════════════════════════════════════

def test_conversation_context_bounded_growth():
    convo = ConversationContext(max_turns=4)
    for i in range(10):
        convo.append("c1", [Message(role=MessageRole.USER, content=f"m{i}")])
    assert convo.size("c1") <= 4


def test_context_manager_assembles_messages_with_history():
    manager = ContextManager()
    base = [
        Message(role=MessageRole.SYSTEM, content="you are helpful"),
        Message(role=MessageRole.USER, content="hi again"),
    ]
    manager.conversations.append("c1", [Message(role=MessageRole.USER, content="hi earlier")])
    manager.conversations.append("c1", [Message(role=MessageRole.ASSISTANT, content="hello!")])
    assembled = manager.assemble_messages(base, conversation_id="c1")
    roles = [m.role for m in assembled]
    assert roles[0] is MessageRole.SYSTEM  # system first
    assert MessageRole.ASSISTANT in roles  # history preserved
    assert assembled[-1].content == "hi again"  # current user turn last


def test_memory_context_in_memory_fallback():
    mem = ai_runtime.MemoryContext(mongo_url="mongodb://__nope__:1", db_name="__nope__")
    assert mem.persistent in {True, False}
    item = mem.put("scope1", "k1", {"data": 42}, tags=["v1"])
    assert item.value == {"data": 42}
    found = mem.get("scope1", "k1")
    assert found is not None and found.value == {"data": 42}
    results = mem.search("scope1", tag="v1")
    assert any(r.key == "k1" for r in results)


# ═════════════════════════════════════════════════════════════════════════
# 9. Tool registry & execution
# ═════════════════════════════════════════════════════════════════════════

def test_tool_registry_register_and_execute():
    registry = ToolRegistry()

    def _add(a: int, b: int) -> int:
        return a + b

    registry.register(
        "add", _add,
        description="Add two integers.",
        parameters=ToolParameter(
            properties={"a": {"type": "integer"}, "b": {"type": "integer"}},
            required=["a", "b"],
        ),
    )
    assert registry.has("add")
    call = ToolCall(id="1", name="add", arguments={"a": 2, "b": 3})
    result_message = registry.execute(call)
    assert '"result": 5' in result_message.content


def test_tool_registry_missing_tool_raises():
    from ai_runtime.tool_calling import ToolNotFoundError
    with pytest.raises(ToolNotFoundError):
        ToolRegistry().execute(ToolCall(id="1", name="nope", arguments={}))


def test_tool_registry_captures_callable_errors():
    registry = ToolRegistry()

    def _boom():
        raise ValueError("kaboom")

    registry.register("boom", _boom, description="raises")
    msg = registry.execute(ToolCall(id="1", name="boom", arguments={}))
    assert '"error"' in msg.content


# ═════════════════════════════════════════════════════════════════════════
# 10. Router & failover
# ═════════════════════════════════════════════════════════════════════════

class _StubProvider(OpenAIProvider):
    """A concrete provider that avoids SDK altogether — used only in
    router-level tests. It is NOT a runtime mock; it is a test double
    injected at test time only."""
    def __init__(self, provider_id: str, configured: bool = True):
        super().__init__(ProviderCredentials(provider_id, api_key="sk" if configured else None))
        self.provider_id = provider_id
        self._forced_error: str | None = None

    def force_error(self, message: str) -> None:
        self._forced_error = message

    def clear_force(self) -> None:
        self._forced_error = None

    def _chat(self, request):
        if self._forced_error is not None:
            raise RuntimeError(self._forced_error)
        return ChatResponse(
            request_id=request.request_id, provider=self.provider_id,
            model=request.model or self.default_model(), content=f"hi from {self.provider_id}",
            usage=TokenUsage(input_tokens=5, output_tokens=2, total_tokens=7),
        )


def test_router_returns_priority_route_when_multiple_configured():
    providers = {
        "openai": _StubProvider("openai"),
        "anthropic": _StubProvider("anthropic"),
        "gemini": _StubProvider("gemini"),
        "openrouter": _StubProvider("openrouter"),
    }
    router = AIRouter(providers=providers)
    decision = router.route(ChatRequest(messages=[Message(role=MessageRole.USER, content="hi")]))
    assert decision.provider == get_settings().default_provider
    assert len(decision.chain) == 4


def test_router_returns_empty_chain_when_nothing_configured():
    providers = {
        "openai": _StubProvider("openai", configured=False),
        "anthropic": _StubProvider("anthropic", configured=False),
        "gemini": _StubProvider("gemini", configured=False),
        "openrouter": _StubProvider("openrouter", configured=False),
    }
    router = AIRouter(providers=providers)
    decision = router.route(ChatRequest(messages=[Message(role=MessageRole.USER, content="hi")]))
    assert decision.chain == [] or decision.reason == "no configured providers"


def test_router_explicit_provider_wins():
    providers = {
        "openai": _StubProvider("openai"),
        "anthropic": _StubProvider("anthropic"),
        "gemini": _StubProvider("gemini"),
        "openrouter": _StubProvider("openrouter"),
    }
    router = AIRouter(providers=providers)
    decision = router.route(ChatRequest(
        messages=[Message(role=MessageRole.USER, content="hi")], provider="anthropic",
    ))
    assert decision.provider == "anthropic"


# ═════════════════════════════════════════════════════════════════════════
# 11. Runtime end-to-end (with stub providers)
# ═════════════════════════════════════════════════════════════════════════

@pytest.fixture()
def stub_runtime(monkeypatch):
    reset_runtime()
    runtime = get_runtime()
    stubs = {name: _StubProvider(name) for name in ("openai", "anthropic", "gemini", "openrouter")}
    runtime._providers = stubs  # noqa: SLF001 — test-only surgery
    runtime._router = AIRouter(providers=stubs, cost_optimizer=runtime._cost)
    # Reset counters
    runtime.cache.clear()
    runtime.logs.clear()
    runtime.tokens.reset()
    runtime.monitor.reset()
    yield runtime, stubs
    reset_runtime()


def test_runtime_chat_end_to_end_succeeds(stub_runtime):
    runtime, stubs = stub_runtime
    response = runtime.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="hello")]))
    assert response.error is None
    assert response.content.startswith("hi from")
    assert response.usage.total_tokens == 7
    logs = runtime.logs.tail(limit=5)
    assert any(entry["status"] == "success" for entry in logs)


def test_runtime_uses_cache_on_second_identical_call(stub_runtime):
    runtime, _ = stub_runtime
    request = ChatRequest(messages=[Message(role=MessageRole.USER, content="cache-me")])
    first = runtime.chat(request)
    second = runtime.chat(request)
    assert first.cached is False and second.cached is True
    assert runtime.cache.stats()["hits"] >= 1


def test_runtime_fails_over_when_primary_errors_transiently(stub_runtime):
    runtime, stubs = stub_runtime
    # Make openai fail with transient error, second in chain succeeds.
    stubs["openai"].force_error("HTTP 503 service unavailable")
    response = runtime.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="try me")]))
    assert response.error is None
    assert response.fallback_used is True
    assert response.provider != "openai"


def test_runtime_returns_error_when_all_providers_fail(stub_runtime):
    runtime, stubs = stub_runtime
    for stub in stubs.values():
        stub.force_error("500 boom")
    response = runtime.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="fail")]))
    assert response.error is not None
    assert response.fallback_used is True
    assert response.attempts >= 2


def test_runtime_streaming_yields_delta_and_terminator(stub_runtime):
    runtime, _ = stub_runtime
    chunks = list(runtime.stream(ChatRequest(
        messages=[Message(role=MessageRole.USER, content="stream me")], stream=True,
    )))
    assert any(c.delta for c in chunks)
    assert chunks[-1].done is True


def test_runtime_records_token_and_cost_usage(stub_runtime):
    runtime, _ = stub_runtime
    runtime.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="usage")]))
    snapshot = runtime.tokens.snapshot()
    assert snapshot["totals"]["calls"] >= 1
    assert snapshot["totals"]["input_tokens"] >= 5


def test_runtime_structured_output_extraction(stub_runtime):
    runtime, stubs = stub_runtime

    class _JsonStub(_StubProvider):
        def _chat(self, request):
            return ChatResponse(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self.default_model(),
                content='{"ok": true, "count": 3}',
                usage=TokenUsage(input_tokens=2, output_tokens=6, total_tokens=8),
            )

    runtime._providers["openai"] = _JsonStub("openai")
    runtime._router = AIRouter(providers=runtime._providers, cost_optimizer=runtime._cost)
    response = runtime.chat(ChatRequest(
        messages=[Message(role=MessageRole.USER, content="json please")],
        response_format="json_object",
        json_schema={"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}},
    ))
    assert response.parsed_json == {"ok": True, "count": 3}


def test_runtime_budget_guard_skips_expensive_call(stub_runtime, monkeypatch):
    runtime, _ = stub_runtime
    # Squeeze the ceiling to be tiny so any real model exceeds it.
    monkeypatch.setattr(runtime._cost, "estimate", lambda p, m, r: SimpleNamespace(
        estimated_cost_usd=999.0, estimated_input_tokens=0, estimated_output_tokens=0,
        provider=p, model=m,
    ))
    response = runtime.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="pricey")]))
    assert response.error is not None
    assert "budget" in (response.error or "").lower() or "ceiling" in (response.error or "").lower()


# ═════════════════════════════════════════════════════════════════════════
# 12. Provider adapter shape tests (no network — SDK translation only)
# ═════════════════════════════════════════════════════════════════════════

def test_openai_messages_translation():
    msgs = [
        Message(role=MessageRole.SYSTEM, content="s"),
        Message(role=MessageRole.USER, content="u"),
        Message(role=MessageRole.TOOL, content='{"r":1}', tool_call_id="t1", name="add"),
    ]
    result = _openai_messages(msgs)
    assert result[0]["role"] == "system"
    assert result[2]["tool_call_id"] == "t1"


def test_openai_tools_translation():
    tools = [ToolDefinition(name="add", description="d", parameters=ToolParameter(properties={"a": {"type": "integer"}}))]
    payload = _openai_style_tools(tools)
    assert payload[0]["type"] == "function"
    assert payload[0]["function"]["name"] == "add"


def test_anthropic_split_extracts_system_and_maps_tool_result():
    system, convo = _split_system([
        Message(role=MessageRole.SYSTEM, content="s1"),
        Message(role=MessageRole.USER, content="u1"),
        Message(role=MessageRole.TOOL, content="tool-out", tool_call_id="tx"),
    ])
    assert "s1" in system
    tool_msg = convo[-1]
    assert tool_msg["role"] == "user"
    assert tool_msg["content"][0]["type"] == "tool_result"


def test_offline_provider_returns_error_response_without_raising():
    provider = OpenAIProvider(ProviderCredentials("openai", api_key=None))
    response = provider.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="hi")]))
    assert response.error is not None
    assert response.provider == "openai"


def test_openai_provider_uses_sdk_when_patched():
    """Verifies the OpenAI adapter really calls the SDK's chat.completions.create."""
    fake_completion = SimpleNamespace(
        choices=[SimpleNamespace(
            message=SimpleNamespace(content="hello from sdk", tool_calls=None),
            finish_reason="stop",
        )],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: fake_completion))
    )
    provider = OpenAIProvider(ProviderCredentials("openai", api_key="sk-test"))
    with patch.object(provider, "_client", return_value=fake_client):
        response = provider.chat(ChatRequest(messages=[Message(role=MessageRole.USER, content="hi")]))
    assert response.content == "hello from sdk"
    assert response.usage.input_tokens == 10
    assert response.cost_usd > 0.0


def test_anthropic_provider_uses_sdk_when_patched():
    fake_message = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="claude speaks")],
        usage=SimpleNamespace(input_tokens=8, output_tokens=4),
        stop_reason="end_turn",
    )
    fake_client = SimpleNamespace(
        messages=SimpleNamespace(create=lambda **k: fake_message),
    )
    provider = AnthropicProvider(ProviderCredentials("anthropic", api_key="sk-ant"))
    with patch.object(provider, "_client", return_value=fake_client):
        response = provider.chat(ChatRequest(messages=[
            Message(role=MessageRole.SYSTEM, content="s"),
            Message(role=MessageRole.USER, content="hi"),
        ]))
    assert response.content == "claude speaks"
    assert response.usage.input_tokens == 8


# ═════════════════════════════════════════════════════════════════════════
# 13. REST endpoints — no V1 regression + new AI Runtime endpoints
# ═════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_v1_health_endpoint_still_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_v1_workspace_unified_execute_unchanged(client):
    response = client.post("/api/workspace/unified-execute", json={"request_text": "أريد خطة نمو للمطعم"})
    assert response.status_code == 200
    body = response.json()
    assert "pipeline" in body and body["pipeline"]["primary_intent"] == "growth_execute"


def test_ai_runtime_config_endpoint(client):
    body = client.get("/api/ai-runtime/config").json()
    assert "default_provider" in body
    assert "total_providers" in body
    assert set(body["total_providers"]) == {"openai", "anthropic", "gemini", "openrouter"}


def test_ai_runtime_models_endpoint(client):
    body = client.get("/api/ai-runtime/models").json()
    assert body["count"] >= 10
    body_filtered = client.get("/api/ai-runtime/models?provider=openai").json()
    assert all(m["provider"] == "openai" for m in body_filtered["models"])


def test_ai_runtime_health_endpoint(client):
    body = client.get("/api/ai-runtime/health").json()
    assert body["status"] in {"healthy", "degraded", "offline"}
    assert len(body["providers"]) == 4


def test_ai_runtime_diagnostics_endpoint(client):
    body = client.get("/api/ai-runtime/diagnostics").json()
    for key in ("providers", "cache", "usage", "latency", "settings", "configured_providers", "prompt_count"):
        assert key in body


def test_ai_runtime_prompts_endpoint(client):
    body = client.get("/api/ai-runtime/prompts").json()
    names = {t["name"] for t in body["templates"]}
    assert "marketing.customer_analysis" in names


def test_ai_runtime_usage_and_logs_endpoints(client):
    usage = client.get("/api/ai-runtime/usage").json()
    assert "tokens" in usage and "cache" in usage
    logs = client.get("/api/ai-runtime/logs?limit=10").json()
    assert "entries" in logs and isinstance(logs["entries"], list)


def test_ai_runtime_cache_clear_endpoint(client):
    response = client.post("/api/ai-runtime/cache/clear")
    assert response.status_code == 200
    assert response.json()["cleared"] is True


def test_ai_runtime_chat_endpoint_returns_error_when_no_keys(client):
    """Without any real key set, the runtime should return an error response
    (not raise HTTP 5xx). This is the core reliability guarantee."""
    body = client.post("/api/ai-runtime/chat", json={
        "messages": [{"role": "user", "content": "hi"}],
    }).json()
    assert body["error"] is not None
    assert "not configured" in body["error"].lower() or "no configured" in body["error"].lower()
