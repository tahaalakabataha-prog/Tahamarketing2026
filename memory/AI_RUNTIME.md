# AI Runtime — Production Documentation
### Marketing OS · Core AI Layer

**Version:** 1.0  ·  **Status:** Production-Ready  ·  **Date:** 2026-01-15

The AI Runtime is the beating heart of Marketing OS. It turns any provider
(OpenAI, Anthropic, Google Gemini, OpenRouter — and any future one) into
a single, uniform surface with production-grade concerns already baked
in: routing, failover, retry, caching, budgets, monitoring, structured
output, tool calling, streaming, prompts, and long-term memory.

Everything below reflects the code that ships in
`backend/ai_runtime/` — no aspirational features, no planning drafts.

---

## 1. Design principles

1. **Provider-agnostic surface.** Consumers speak `ChatRequest` /
   `ChatResponse` — never a raw SDK object.
2. **Boots on any machine.** Missing API keys never raise; the affected
   provider simply reports `status=offline`. The runtime remains fully
   introspectable.
3. **No mocks in production paths.** All 4 providers use their real
   official SDK. Test doubles live only in the test suite, injected by
   `patch.object`.
4. **Extension over rewrite.** V1 endpoints, orchestrator, business
   processes and V2 Task Engine are untouched. AI Runtime is a new
   parallel package (`backend/ai_runtime/`).
5. **Every subsystem is independently swappable.** Cache, cost, retry,
   router, logs, monitoring, memory, tools — each is a small class with
   a stable public API.

---

## 2. Package layout

```
backend/ai_runtime/
├── __init__.py            # Public surface (35 symbols)
├── config.py              # RuntimeSettings, ProviderCredentials
├── contracts.py           # ChatRequest, ChatResponse, Message, ToolCall, …
├── models_catalog.py      # Model specs + prices (11 models across 4 providers)
├── cache.py               # ResponseCache (LRU + TTL)
├── retry.py               # RetryPolicy (exponential backoff + jitter)
├── json_validator.py      # JSON extraction + minimal JSON-Schema check
├── cost_optimizer.py      # CostOptimizer + CostEstimate
├── logs.py                # AILogs (structured ring buffer)
├── monitoring.py          # TokenUsageTracker + RuntimeMonitor
├── prompts.py             # PromptManager + PromptRegistry + 5 built-ins
├── context.py             # ContextManager + ConversationContext + MemoryContext
├── tool_calling.py        # ToolRegistry + ToolCall execution
├── router.py              # AIRouter + RouteDecision + failover chain
├── providers.py           # OpenAI, Anthropic, Gemini, OpenRouter adapters
├── runtime.py             # AIRuntime facade (singleton via get_runtime())
└── capabilities.py        # AIRuntimeLLMCapability (V2 Capability bridge)
```

---

## 3. Configuration

All settings are read from environment variables at process boot.
Reload with `ai_runtime.reload_settings()`.

| Env var | Default | Purpose |
|---------|---------|---------|
| `OPENAI_API_KEY` | — | Required to enable OpenAI. |
| `OPENAI_BASE_URL` | — | Custom base URL (Azure/self-hosted). |
| `OPENAI_ORG_ID` | — | Organization id. |
| `OPENAI_DEFAULT_MODEL` | `gpt-4o-mini` | Default model for provider. |
| `ANTHROPIC_API_KEY` | — | Required to enable Claude. |
| `ANTHROPIC_DEFAULT_MODEL` | `claude-sonnet-4-5-20250929` | Default model. |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | — | Required to enable Gemini. |
| `GEMINI_DEFAULT_MODEL` | `gemini-2.5-flash` | Default model. |
| `OPENROUTER_API_KEY` | — | Required to enable OpenRouter. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Endpoint. |
| `OPENROUTER_DEFAULT_MODEL` | `openai/gpt-4o-mini` | Default routed model. |
| `EMERGENT_LLM_KEY` | — | Falls back for openai/anthropic/gemini text. |
| `AI_RUNTIME_DEFAULT_PROVIDER` | `openai` | First provider tried. |
| `AI_RUNTIME_FALLBACK_ORDER` | `openai,anthropic,gemini,openrouter` | Failover order. |
| `AI_RUNTIME_STRATEGY` | `priority` | `priority` \| `cost` \| `latency`. |
| `AI_RUNTIME_MAX_INPUT_TOKENS` | `16000` | Soft input guard. |
| `AI_RUNTIME_MAX_OUTPUT_TOKENS` | `2048` | Default `max_tokens`. |
| `AI_RUNTIME_DEFAULT_TEMPERATURE` | `0.4` | Default temperature. |
| `AI_RUNTIME_REQUEST_TIMEOUT` | `60.0` | Per-provider timeout (seconds). |
| `AI_RUNTIME_RETRY_ATTEMPTS` | `3` | Attempts per provider. |
| `AI_RUNTIME_RETRY_BACKOFF_BASE` | `0.5` | Exponential base (s). |
| `AI_RUNTIME_RETRY_BACKOFF_MAX` | `8.0` | Cap (s). |
| `AI_RUNTIME_CACHE_ENABLED` | `true` | Enable response cache. |
| `AI_RUNTIME_CACHE_TTL` | `900` | Cache TTL (s). |
| `AI_RUNTIME_CACHE_MAX_ENTRIES` | `512` | LRU capacity. |
| `AI_RUNTIME_LOGGING_ENABLED` | `true` | Ring-buffer logs. |
| `AI_RUNTIME_LOG_MAX_ENTRIES` | `1000` | Log capacity. |
| `AI_RUNTIME_MONITORING_WINDOW` | `3600` | Rolling window (s). |
| `AI_RUNTIME_DAILY_BUDGET_USD` | `25.0` | Daily total ceiling. |
| `AI_RUNTIME_REQUEST_CEILING_USD` | `1.0` | Per-request ceiling. |

---

## 4. Contracts (canonical shapes)

```python
Message      { role, content, name?, tool_call_id?, tool_calls? }
ChatRequest  { messages, provider?, model?, temperature?, max_tokens?,
               top_p?, stop?, stream, tools[], tool_choice?,
               response_format?, json_schema?, conversation_id?,
               correlation_id?, metadata, cache_key?, bypass_cache }
ChatResponse { request_id, provider, model, content, tool_calls[],
               finish_reason?, usage{input,output,total},
               latency_ms, cost_usd, cached, parsed_json?,
               attempts, fallback_used, error?, created_at }
```

---

## 5. Runtime lifecycle (one call)

```
consumer  ─►  runtime.chat(request)
                │
                ├─ 1. ContextManager.assemble_messages()  ← add history + memory
                ├─ 2. ResponseCache.get()                 ← return cached if hit
                ├─ 3. AIRouter.route()                    ← primary + failover chain
                │      strategy in {priority, cost, latency}
                ├─ 4. For (provider, model) in chain:
                │       ├─ CostOptimizer.estimate() → BudgetGuard
                │       └─ RetryPolicy loop:
                │           provider._chat(request)  ← real SDK call
                │           on transient error → sleep + retry
                │           on non-transient   → break, fall over
                ├─ 5. json_validator.extract_json() + validate_against_schema()
                ├─ 6. ContextManager.record_turn()
                ├─ 7. ResponseCache.put()
                ├─ 8. TokenUsageTracker.record() + RuntimeMonitor.record()
                └─ 9. AILogs.record()
                    ▼
                ChatResponse
```

---

## 6. Provider adapters

| Adapter | SDK | Streaming | Tools | JSON mode | Vision |
|---------|-----|-----------|-------|-----------|--------|
| `OpenAIProvider` | `openai` | ✅ | ✅ (function calling) | ✅ | ✅ |
| `AnthropicProvider` | `anthropic` | ✅ | ✅ (native tools) | via prompt | ✅ |
| `GeminiProvider` | `google-generativeai` | ✅ | ✅ (function_declarations) | ✅ (`response_mime_type`) | ✅ |
| `OpenRouterProvider` | `openai` (base_url override) | ✅ | ✅ | ✅ | model-dependent |

Every adapter subclasses `BaseAIProvider` which enforces:
* Latency measurement in ms.
* Exception → `ChatResponse.error` (never propagates).
* Health snapshot with `error_rate` + `consecutive_failures`.
* Lazy SDK import — package loads even when SDK is uninstalled.
* Cost computation via the shared catalog (never SDK-provided).

Adding a **new provider** is 3 steps:
1. Subclass `BaseAIProvider`, implement `_chat` (+ optional `_stream`).
2. Add a `ProviderCredentials` entry to `config._load_settings()`.
3. Add it to `AIRuntime.__init__` and to `fallback_order`.

---

## 7. Router & failover

`AIRouter.route(request) → RouteDecision(provider, model, chain, reason)`.

Selection precedence:
1. `request.provider` explicit → use it verbatim.
2. `strategy=cost` → `CostOptimizer.choose_cheapest(request, eligible)`.
3. `strategy=latency` → first eligible provider with `tier=fast` default.
4. Default → `settings.default_provider` (fallback to first eligible).

Failover chain = primary + every other configured provider (from
`fallback_order`), each retried per `RetryPolicy`. Non-transient errors
skip retry and move to the next provider immediately.

---

## 8. Cost optimizer & budget guards

`CostOptimizer.estimate(provider, model, request)` returns:

```python
CostEstimate(provider, model, estimated_input_tokens,
             estimated_output_tokens, estimated_cost_usd)
```

**Two guards** run before every provider attempt:

* **Per-request ceiling** — `AI_RUNTIME_REQUEST_CEILING_USD` (default $1).
* **Daily budget** — cumulative cost + estimate ≤
  `AI_RUNTIME_DAILY_BUDGET_USD` (default $25).

If either is breached the attempt is skipped and the chain moves on.

---

## 9. Response cache

* Key: `sha256(sort_keys(messages + provider + model + temperature +
  max_tokens + top_p + response_format + json_schema + tools +
  tool_choice))`.
* Semantics: LRU + TTL, thread-safe.
* Never caches error responses or streaming requests.
* Bypassable per-request via `bypass_cache=True`.

---

## 10. Prompt manager & registry

Templates are declared as:

```python
PromptTemplate(
    name="marketing.customer_analysis",
    system="You are …",
    user="Analyze customer: {customer_description}, …",
    variables=["customer_description", "sector", "business_size", "needs"],
    output_format="json",
    tags=["marketing", "customer"],
)
```

Rendering: `manager.render(template, values) → List[Message]`. Missing
variable → `PromptTemplateError` (never silent).

Built-in templates (registered on `get_runtime()`):

* `marketing.customer_analysis` (JSON)
* `marketing.market_analysis` (JSON)
* `marketing.content_generation` (text)
* `marketing.strategy_synthesis` (JSON)
* `marketing.image_brief` (text)

---

## 11. Context manager

* **`ConversationContext`** — bounded (`max_turns=40`) in-memory history
  per `conversation_id`. Turns are auto-injected before the current user
  message in `AIRuntime.chat()` when `conversation_id` is set.
* **`MemoryContext`** — long-term key/value memory scoped by string,
  persisted in MongoDB when `MONGO_URL`+`DB_NAME` are available (falls
  back to in-process store otherwise). Search by tag.

Both surfaces are unified behind `ContextManager.assemble_messages()`
which composes: system messages → memory summary (if scope) → history
→ current user turn.

---

## 12. Tool calling

```python
runtime.tools.register(
    "add", callable_,
    description="Add two integers.",
    parameters=ToolParameter(properties=…, required=…),
)
response = runtime.chat(ChatRequest(
    messages=[…],
    tools=runtime.tools.list_definitions(),
))
for call in response.tool_calls:
    tool_result_message = runtime.tools.execute(call)
    # append tool_result_message to conversation and re-invoke runtime.chat
```

Every provider translates `ToolDefinition` to its native schema:
* OpenAI/OpenRouter → `{type:"function", function:{name,description,parameters}}`
* Anthropic → `{name, description, input_schema}`
* Gemini → `{function_declarations:[…]}`

Tool executor swallows callable exceptions and emits `{"error": "…"}`
into a `tool` message so the model can react.

---

## 13. Streaming

`runtime.stream(request)` yields `StreamChunk(delta, done, finish_reason,
tool_call_delta?)`. On streaming, cache is bypassed. Conversation
history is still updated on completion with the concatenated content.

---

## 14. Structured output & JSON validation

Set `response_format="json_object"` for provider-side JSON mode. The
runtime additionally:

* Runs `extract_json(response.content)` (finds first balanced
  `{}`/`[]`), and stores the result on `response.parsed_json`.
* If `json_schema` is provided, runs a minimal JSON-Schema check (`type`,
  `required`, `properties`, `enum`, `items`).

---

## 15. Retry & failover semantics

* Transient markers (any substring, case-insensitive): `rate_limit`,
  `429`, `500`, `502`, `503`, `504`, `timeout`, `overloaded`,
  `resource_exhausted`, `service unavailable`, `internal server error`,
  `connection error/reset/aborted`, `temporarily unavailable`.
* Backoff: `min(base * 2^(attempt-1), max)` with optional jitter.
* On non-transient error → next provider immediately (no retry).
* On all-failure → `ChatResponse.error` populated, `attempts` and
  `fallback_used` reflect the reality.

---

## 16. Monitoring & tracking

* **`TokenUsageTracker`** — rolling window + lifetime + per-day cost.
  Snapshot columns: `provider`, `model`, `calls`, `input_tokens`,
  `output_tokens`, `cost_usd`.
* **`RuntimeMonitor`** — rolling latency per provider: p50, p95, avg,
  success_rate, error_rate.
* **`AILogs`** — one structured entry per `runtime.chat()` call
  (success / error / cached), including prompt preview, correlation id,
  conversation id, attempts, fallback flag.

---

## 17. REST endpoints (new, non-breaking)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/ai-runtime/config` | Current settings + configured providers. |
| GET | `/api/ai-runtime/models` | Model catalog (`?provider=…`). |
| GET | `/api/ai-runtime/health` | Provider health snapshots. |
| GET | `/api/ai-runtime/usage` | Token & cost usage + cache + latency. |
| GET | `/api/ai-runtime/logs` | Recent structured logs (`?limit=&provider=&status=`). |
| GET | `/api/ai-runtime/diagnostics` | Everything the runtime knows. |
| GET | `/api/ai-runtime/prompts` | Registered prompt templates. |
| POST | `/api/ai-runtime/chat` | Full `ChatRequest` → `ChatResponse`. |
| POST | `/api/ai-runtime/complete` | Simplified completion. |
| POST | `/api/ai-runtime/cache/clear` | Flush the response cache. |

---

## 18. Integration with V2 Capability Runtime

`ai_runtime.AIRuntimeLLMCapability` is a real `LLMCapability` (Epic 2)
backed by the AI Runtime — drop-in replacement for the mock capabilities.
Register it into a `CapabilityRegistry` with
`ai_runtime.register_default_llm_capability(registry, runtime)`.

Existing Task Engine code (Epic 1 + 4) can now execute real tasks by
resolving this capability from the registry — no other change required.

---

## 19. Test coverage

`backend/tests/test_ai_runtime.py` — **55 tests, all passing**, covering:

* Contracts & config (3)
* Model catalog & cost (3)
* Cache (5)
* Retry (2)
* JSON validation (4)
* Cost optimizer (2)
* Prompt manager (3)
* Context manager & memory (3)
* Tool registry (3)
* Router & failover (3)
* Runtime end-to-end via stub providers (8)
* Provider adapter shape + SDK patching (5)
* REST endpoints (10)

Combined with the existing suite: **196 tests passing**, **2
pre-existing Epic 3 test bugs unchanged**, **1 skipped**. Zero
regressions.

---

## 20. Operational quick-reference

```bash
# Enable a provider on the fly (no restart required if reload_settings called)
export OPENAI_API_KEY="sk-…"

# Change strategy
export AI_RUNTIME_STRATEGY=cost
export AI_RUNTIME_DAILY_BUDGET_USD=100

# Restart backend
sudo supervisorctl restart backend

# Verify
curl -s $BACKEND/api/ai-runtime/health | jq
curl -s $BACKEND/api/ai-runtime/models?provider=openai | jq
curl -sX POST $BACKEND/api/ai-runtime/complete \
     -H 'Content-Type: application/json' \
     -d '{"messages":[{"role":"user","content":"اكتب شعارًا لمقهى صحي"}]}' | jq
```

**Nothing else is required to move Marketing OS from Rule-Based to
AI-Native.** Every downstream layer (Task Engine, Orchestrator, Business
Processes, Services) can now opt into the runtime by consuming
`AIRuntimeLLMCapability` from the shared `CapabilityRegistry` — with
zero API-surface changes.
