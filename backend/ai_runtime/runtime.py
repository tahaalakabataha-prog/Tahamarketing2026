"""
AI Runtime — Main facade.

`AIRuntime` is the single entrypoint the rest of the platform talks to.
It wires together every subsystem: providers, router, cost optimizer,
retry, failover, cache, prompt manager, context manager, tool registry,
monitoring, logs, and structured output.

Contract:
    runtime = get_runtime()               # process-wide singleton
    response = runtime.chat(ChatRequest(...))
    for chunk in runtime.stream(ChatRequest(..., stream=True)): ...

Nothing about the runtime is asyncio-dependent — it lives entirely in
synchronous world so it can be called from any FastAPI endpoint without
event-loop juggling.
"""
from __future__ import annotations

import threading
from typing import Dict, Iterator, List, Optional

from .cache import ResponseCache, compute_cache_key
from .config import get_settings
from .context import ContextManager, ConversationContext, MemoryContext
from .contracts import (
    ChatRequest,
    ChatResponse,
    Message,
    ProviderHealthSnapshot,
    StreamChunk,
    ToolCall,
)
from .cost_optimizer import CostOptimizer
from .json_validator import extract_json, validate_against_schema
from .logs import AILogs
from .monitoring import RuntimeMonitor, TokenUsageTracker
from .prompts import PromptManager, PromptRegistry, PromptTemplate, build_default_registry
from .providers import (
    AnthropicProvider,
    BaseAIProvider,
    GeminiProvider,
    OpenAIProvider,
    OpenRouterProvider,
)
from .retry import RetryPolicy, is_transient
from .router import AIRouter, RouteDecision
from .tool_calling import ToolRegistry


class BudgetExceededError(RuntimeError):
    pass


class AIRuntime:
    def __init__(self) -> None:
        settings = get_settings()
        # ── providers ──
        self._providers: Dict[str, BaseAIProvider] = {
            "openai": OpenAIProvider(settings.openai),
            "anthropic": AnthropicProvider(settings.anthropic),
            "gemini": GeminiProvider(settings.gemini),
            "openrouter": OpenRouterProvider(settings.openrouter),
        }
        # ── infrastructure ──
        self._cost = CostOptimizer()
        self._router = AIRouter(providers=self._providers, cost_optimizer=self._cost)
        self._retry = RetryPolicy(
            attempts=settings.retry_attempts,
            backoff_base=settings.retry_backoff_base,
            backoff_max=settings.retry_backoff_max,
        )
        self._cache = ResponseCache(
            max_entries=settings.cache_max_entries,
            ttl_seconds=settings.cache_ttl_seconds,
            enabled=settings.cache_enabled,
        )
        self._monitor = RuntimeMonitor(window_seconds=settings.monitoring_window_seconds)
        self._tokens = TokenUsageTracker(window_seconds=settings.monitoring_window_seconds)
        self._logs = AILogs(max_entries=settings.log_max_entries, enabled=settings.logging_enabled)
        self._prompts = PromptManager()
        self._prompt_registry = build_default_registry()
        self._context = ContextManager(conversations=ConversationContext(), memory=MemoryContext())
        self._tools = ToolRegistry()
        self._lock = threading.Lock()

    # ── introspection ──
    @property
    def providers(self) -> Dict[str, BaseAIProvider]:
        return dict(self._providers)

    @property
    def router(self) -> AIRouter:
        return self._router

    @property
    def prompt_registry(self) -> PromptRegistry:
        return self._prompt_registry

    @property
    def prompts(self) -> PromptManager:
        return self._prompts

    @property
    def context(self) -> ContextManager:
        return self._context

    @property
    def tools(self) -> ToolRegistry:
        return self._tools

    @property
    def cache(self) -> ResponseCache:
        return self._cache

    @property
    def logs(self) -> AILogs:
        return self._logs

    @property
    def tokens(self) -> TokenUsageTracker:
        return self._tokens

    @property
    def monitor(self) -> RuntimeMonitor:
        return self._monitor

    @property
    def cost_optimizer(self) -> CostOptimizer:
        return self._cost

    # ── health & diagnostics ──
    def provider_snapshots(self) -> List[ProviderHealthSnapshot]:
        result: List[ProviderHealthSnapshot] = []
        for provider in self._providers.values():
            snapshot = provider.snapshot()
            # augment with monitor stats
            monitor_stats = self._monitor.per_provider().get(provider.provider_id, {})
            if monitor_stats:
                snapshot = snapshot.model_copy(update={
                    "latency_ms": monitor_stats.get("avg_ms", 0.0),
                    "error_rate": monitor_stats.get("error_rate", snapshot.error_rate),
                })
            result.append(snapshot)
        return result

    def diagnostics(self) -> Dict[str, object]:
        settings = get_settings()
        return {
            "providers": [snap.model_dump(mode="json") for snap in self.provider_snapshots()],
            "cache": self._cache.stats(),
            "usage": self._tokens.snapshot(),
            "latency": self._monitor.per_provider(),
            "settings": {
                "default_provider": settings.default_provider,
                "fallback_order": settings.fallback_order,
                "strategy": settings.strategy,
                "cache_enabled": settings.cache_enabled,
                "cache_ttl_seconds": settings.cache_ttl_seconds,
                "retry_attempts": settings.retry_attempts,
                "daily_cost_budget_usd": settings.daily_cost_budget_usd,
                "per_request_cost_ceiling_usd": settings.per_request_cost_ceiling_usd,
                "max_input_tokens": settings.max_input_tokens,
                "max_output_tokens": settings.max_output_tokens,
            },
            "configured_providers": self._router.configured_providers(),
            "prompt_count": len(self._prompt_registry.list_all()),
            "registered_tools": [t.model_dump() for t in self._tools.list_definitions()],
        }

    # ── budget check ──
    def _guard_budget(self, provider: str, model: str, request: ChatRequest) -> None:
        settings = get_settings()
        estimate = self._cost.estimate(provider, model, request)
        if estimate.estimated_cost_usd > settings.per_request_cost_ceiling_usd:
            raise BudgetExceededError(
                f"estimated cost {estimate.estimated_cost_usd:.4f} USD exceeds per-request ceiling "
                f"{settings.per_request_cost_ceiling_usd:.4f} USD"
            )
        if self._tokens.cost_today() + estimate.estimated_cost_usd > settings.daily_cost_budget_usd:
            raise BudgetExceededError(
                f"daily cost budget {settings.daily_cost_budget_usd:.4f} USD would be exceeded"
            )

    # ── chat ──
    def chat(self, request: ChatRequest) -> ChatResponse:
        # 1. Assemble messages with conversation + memory context.
        assembled = self._context.assemble_messages(
            base_messages=list(request.messages),
            conversation_id=request.conversation_id,
            memory_scope=request.metadata.get("memory_scope"),
            memory_tags=request.metadata.get("memory_tags"),
        )
        request_with_context = request.model_copy(update={"messages": assembled})

        # 2. Try cache first.
        cached = self._cache.get(request_with_context)
        if cached is not None:
            self._logs.record(
                request_id=cached.request_id, provider=cached.provider, model=cached.model,
                status="cached", latency_ms=cached.latency_ms,
                input_tokens=cached.usage.input_tokens, output_tokens=cached.usage.output_tokens,
                cost_usd=0.0, attempts=cached.attempts, fallback_used=cached.fallback_used,
                cached=True, correlation_id=request.correlation_id, conversation_id=request.conversation_id,
                prompt_preview=_prompt_preview(assembled),
            )
            return cached

        # 3. Route + failover loop.
        decision = self._router.route(request_with_context)
        response = self._execute_with_failover(request_with_context, decision)

        # 4. Structured output extraction / validation.
        if request.response_format == "json_object" or request.json_schema:
            self._maybe_parse_and_validate(response, request.json_schema)

        # 5. Record conversation turn.
        self._context.record_turn(
            request.conversation_id,
            request_messages=list(request.messages),
            response_content=response.content,
        )

        # 6. Cache successful response.
        if response.error is None:
            self._cache.put(request_with_context, response)

        # 7. Bookkeeping.
        self._logs.record(
            request_id=response.request_id, provider=response.provider, model=response.model,
            status="success" if response.error is None else "error",
            latency_ms=response.latency_ms,
            input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens,
            cost_usd=response.cost_usd, attempts=response.attempts,
            fallback_used=response.fallback_used, cached=False, error=response.error,
            correlation_id=request.correlation_id, conversation_id=request.conversation_id,
            prompt_preview=_prompt_preview(assembled),
        )
        return response

    def _execute_with_failover(self, request: ChatRequest, decision: RouteDecision) -> ChatResponse:
        last_response: Optional[ChatResponse] = None
        attempts_total = 0
        fallback_used = False

        chain = decision.chain or [(decision.provider, decision.model)]
        for step_index, (provider_id, model) in enumerate(chain):
            provider = self._providers.get(provider_id)
            if provider is None:
                continue

            # Budget guard: skip this pair if it would break the budget.
            try:
                self._guard_budget(provider_id, model, request)
            except BudgetExceededError as budget_error:
                last_response = ChatResponse(
                    request_id=request.request_id, provider=provider_id, model=model,
                    error=str(budget_error),
                )
                continue

            # Retry loop for this provider.
            for attempt in range(1, self._retry.attempts + 1):
                attempts_total += 1
                per_call_request = request.model_copy(update={"provider": provider_id, "model": model})
                response = provider.chat(per_call_request)
                self._monitor.record(
                    provider_id, success=(response.error is None),
                    latency_ms=response.latency_ms,
                )
                if response.error is None:
                    response.attempts = attempts_total
                    response.fallback_used = fallback_used
                    self._tokens.record(
                        provider=response.provider, model=response.model,
                        input_tokens=response.usage.input_tokens,
                        output_tokens=response.usage.output_tokens,
                        cost_usd=response.cost_usd,
                    )
                    return response
                last_response = response
                # Non-transient error → break out of retry, go to next provider.
                if not is_transient(response.error or ""):
                    break
                if attempt < self._retry.attempts:
                    self._retry.sleep(self._retry.next_delay(attempt))

            fallback_used = True  # any subsequent step is a fallback

        # Every attempt failed. Return the last response (with metadata).
        if last_response is None:
            last_response = ChatResponse(
                request_id=request.request_id, provider=decision.provider,
                model=decision.model, error="no attempts executed",
            )
        last_response.attempts = attempts_total or 1
        last_response.fallback_used = fallback_used
        return last_response

    def _maybe_parse_and_validate(self, response: ChatResponse, schema: Optional[Dict[str, object]]) -> None:
        if response.error:
            return
        parsed = extract_json(response.content)
        if parsed is not None:
            response.parsed_json = parsed
        if schema:
            ok, errors = validate_against_schema(parsed, schema)  # type: ignore[arg-type]
            if not ok:
                response.metadata_json_errors = errors  # attribute-only, not part of contract

    # ── streaming ──
    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        # Streaming skips cache and skips context assembly's memory hydration
        # for simplicity — conversation history is still injected.
        assembled = self._context.assemble_messages(
            base_messages=list(request.messages),
            conversation_id=request.conversation_id,
        )
        streamed_request = request.model_copy(update={"messages": assembled, "stream": True})
        decision = self._router.route(streamed_request)
        provider = self._providers.get(decision.provider)
        if provider is None:
            yield StreamChunk(
                request_id=request.request_id, provider=decision.provider, model=decision.model,
                delta="", done=True, finish_reason="no provider",
            )
            return
        buffer: List[str] = []
        for chunk in provider.stream(streamed_request.model_copy(update={"provider": decision.provider, "model": decision.model})):
            buffer.append(chunk.delta)
            yield chunk
        # Record turn on completion.
        self._context.record_turn(
            request.conversation_id,
            request_messages=list(request.messages),
            response_content="".join(buffer),
        )

    # ── tool execution helper ──
    def execute_tool_calls(self, calls: List[ToolCall]) -> List[Message]:
        return [self._tools.execute(call) for call in calls]

    # ── prompt rendering helper ──
    def render_prompt(self, template_name: str, values: Dict[str, object]) -> List[Message]:
        template: PromptTemplate = self._prompt_registry.get(template_name)
        return self._prompts.render(template, values)


# ── module-level singleton ─────────────────────────────────────────────────
_runtime_lock = threading.Lock()
_runtime_singleton: Optional[AIRuntime] = None


def get_runtime() -> AIRuntime:
    global _runtime_singleton
    if _runtime_singleton is None:
        with _runtime_lock:
            if _runtime_singleton is None:
                _runtime_singleton = AIRuntime()
    return _runtime_singleton


def reset_runtime() -> None:
    """For tests only — resets the process-wide singleton."""
    global _runtime_singleton
    with _runtime_lock:
        _runtime_singleton = None


# ── helpers ────────────────────────────────────────────────────────────────
def _prompt_preview(messages: List[Message]) -> str:
    for msg in messages:
        if msg.role.value == "user":
            return msg.content
    return messages[-1].content if messages else ""
