# Brain Framework — Production Documentation
### Marketing OS · Universal Brain Host

**Version:** 1.0  ·  **Status:** Production-Ready  ·  **Date:** 2026-01-15

The Brain Framework is the substrate every future Marketing OS brain
runs on. It provides discovery, lifecycle, scheduling, communication,
metrics, tooling, prompts, memory, and diagnostics — so **adding a new
brain is literally "drop a folder and register a class."** No other
layer changes.

Everything below reflects what ships in `backend/brain_framework/`.

---

## 1. Design principles

1. **Single host, many brains.** All brains live in one framework
   instance. The framework never assumes what a brain does — only that
   it implements `run(BrainRequest) → BrainResponse`.
2. **Executive-compatible.** Every registration is mirrored into
   `executive.default_brain_registry()`, so Executive's `BrainSelector`
   picks up new brains instantly.
3. **AI-Runtime aware, AI-Runtime optional.** Tools, prompts and memory
   piggy-back on AI Runtime when it's available; when it isn't, the
   framework degrades gracefully to in-process equivalents.
4. **Additive.** No V1, V2 kernel, AI Runtime, or Executive endpoint is
   modified. 15 new endpoints under `/api/brains/*`.

---

## 2. Package layout

```
backend/brain_framework/
├── __init__.py           # Public surface (48 symbols)
├── contracts.py          # BrainSpec/Stats/Status/BusMessage/Collaboration/QueuedTask + enums
├── config.py             # BrainFrameworkSettings (17 env vars)
├── base.py               # BaseBrain + FrameworkNullBrain
├── registry.py           # BrainRegistry (mirrors to executive)
├── discovery.py          # BrainDiscovery + BrainLoader + DiscoveredBrain
├── lifecycle.py          # BrainLifecycleManager (state machine) + CapabilityEngine
├── communication.py      # CommunicationBus + ConflictResolver + CollaborationEngine
├── scheduling.py         # PrioritySystem + ExecutionQueue + Scheduler
├── context.py            # BrainContextManager + BrainSharedMemory + BrainKnowledgeLayer
├── tooling.py            # BrainToolManager + BrainPromptManager
├── observability.py      # BrainMetrics + BrainMonitoring + BrainDiagnostics
├── runtime.py            # BrainRuntime + BrainLogger
└── manager.py            # BrainManager (facade + singleton)
```

15 files, ~1,800 lines, zero domain-specific code.

---

## 3. The 25 components (map to code)

| # | Component | File · Class |
|---|-----------|-------|
| 1 | Brain Manager | `manager.py::BrainManager` |
| 2 | Brain Runtime | `runtime.py::BrainRuntime` |
| 3 | Brain Loader | `discovery.py::BrainLoader` |
| 4 | Brain Registry | `registry.py::BrainRegistry` |
| 5 | Brain Lifecycle Manager | `lifecycle.py::BrainLifecycleManager` |
| 6 | Brain Discovery | `discovery.py::BrainDiscovery` |
| 7 | Brain Capability Engine | `lifecycle.py::CapabilityEngine` |
| 8 | Brain Communication Bus | `communication.py::CommunicationBus` |
| 9 | Brain Collaboration Engine | `communication.py::CollaborationEngine` |
| 10 | Brain Conflict Resolver | `communication.py::ConflictResolver` |
| 11 | Brain Priority System | `scheduling.py::PrioritySystem` |
| 12 | Brain Execution Queue | `scheduling.py::ExecutionQueue` |
| 13 | Brain Scheduler | `scheduling.py::Scheduler` |
| 14 | Brain Context Manager | `context.py::BrainContextManager` |
| 15 | Brain Shared Memory | `context.py::BrainSharedMemory` |
| 16 | Brain Knowledge Layer | `context.py::BrainKnowledgeLayer` |
| 17 | Brain Tool Manager | `tooling.py::BrainToolManager` |
| 18 | Brain Prompt Manager | `tooling.py::BrainPromptManager` |
| 19 | Brain Metrics | `observability.py::BrainMetrics` |
| 20 | Brain Monitoring | `observability.py::BrainMonitoring` |
| 21 | Brain Diagnostics | `observability.py::BrainDiagnostics` |
| 22 | Brain Configuration | `config.py::BrainFrameworkSettings` |
| 23 | Brain API | 15 endpoints in `server.py` under `/api/brains/*` |
| 24 | Brain Tests | `tests/test_brain_framework.py` — 39 tests |
| 25 | Brain Documentation | this file |

---

## 4. Configuration (`config.py`)

| Env var | Default | Purpose |
|---------|---------|---------|
| `BRAINS_ROOT` | `/app/backend/brains` | Discovery folder. |
| `BRAINS_DISCOVERY_INCLUDE` | *(all)* | Comma-list of allowed folder names. |
| `BRAINS_DISCOVERY_EXCLUDE` | `__pycache__,.git,tests` | Comma-list to skip. |
| `BRAINS_AUTO_DISCOVER` | `true` | Auto-run discovery on manager construction. |
| `BRAINS_AUTO_REGISTER_EXECUTIVE` | `true` | Mirror to Executive registry. |
| `BRAINS_STARTUP_TIMEOUT` | `15.0` | Seconds. |
| `BRAINS_REQUEST_TIMEOUT` | `60.0` | Per-request timeout hint. |
| `BRAINS_MAX_FAILURES_PAUSE` | `5` | Consecutive failures → PAUSED. |
| `BRAINS_QUEUE_MAX` | `500` | ExecutionQueue capacity. |
| `BRAINS_SCHEDULER_TICK` | `0.05` | Reserved. |
| `BRAINS_MAX_CONCURRENCY` | `4` | Max concurrent scheduler executions. |
| `BRAINS_DEFAULT_COLLAB` | `aggregate` | Default collab strategy. |
| `BRAINS_CONFLICT_GAP` | `0.15` | Min confidence delta to declare a winner. |
| `BRAINS_METRICS_WINDOW` | `3600` | Rolling metric window (s). |
| `BRAINS_ALERT_ERROR_RATE` | `0.25` | Alert threshold in monitoring. |
| `BRAINS_LOGS_MAX` | `1000` | Log ring buffer size. |
| `BRAINS_BUS_BUFFER` | `500` | Bus ring buffer size. |

---

## 5. Adding a new brain (the entire recipe)

Drop a package under `BRAINS_ROOT` (default `/app/backend/brains/`):

```
/app/backend/brains/
└── customer/
    └── __init__.py   ← this file
```

Contents of `__init__.py`:

```python
from brain_framework import BaseBrain, BrainSpec, BrainPriorityTier
from executive import BrainMetadata, BrainCapability, BrainRequest, BrainResponse


class Brain(BaseBrain):
    def __init__(self):
        metadata = BrainMetadata(
            id="customer_intelligence",
            name="Customer Brain",
            capabilities=[BrainCapability(id="customer_intelligence")],
            supported_actions=["analyze", "review"],
            confidence_baseline=0.85,
            keywords=["customer", "عميل"],
        )
        super().__init__(
            metadata,
            spec=BrainSpec(
                id=metadata.id, metadata=metadata,
                version="1.0.0", priority=BrainPriorityTier.P1,
                tags=["marketing", "customer"],
            ),
        )

    def on_load(self) -> None:
        # Register private prompts, tools, warm caches, etc.
        return None

    def run(self, request: BrainRequest) -> BrainResponse:
        # 1. Optional: call self.knowledge / self.shared_memory / self.tools
        # 2. Optional: call ai_runtime.get_runtime().chat(...)
        # 3. Return a structured BrainResponse
        return BrainResponse(
            brain_id=self.id, step_id=request.step_id, status="completed",
            output={...}, confidence=0.9,
            reasoning=["…"], errors=[],
        )
```

That's it. **Zero other files touched.** Discovery + Loader will pick
this up on next boot (or via `POST /api/brains/discover`), the
framework injects `tools/prompts/knowledge/shared_memory/bus/context_manager`,
transitions the lifecycle to `READY`, and both the framework AND the
Executive can immediately route requests to it.

Alternative: register a class directly at runtime:

```python
from brain_framework import get_manager
get_manager().register_class(MyBrain)
```

---

## 6. Lifecycle state machine

```
REGISTERED ─► LOADING ─► READY ⇄ BUSY
                │          │       │
                │          ▼       ▼
                │        PAUSED  ERRORED
                │          │       │
                ▼          ▼       ▼
             UNLOADED  UNLOADED  UNLOADED
```

Transitions are enforced by `BrainLifecycleManager._ALLOWED`. Illegal
transitions raise `BrainLifecycleError`. After
`BRAINS_MAX_FAILURES_PAUSE` consecutive failures the brain is
auto-moved to `PAUSED`.

Health is derived from consecutive failure count:
* 0 failures → HEALTHY
* 1-2 failures → DEGRADED
* ≥3 failures → UNHEALTHY

---

## 7. Runtime lifecycle (one call)

```
BrainManager.execute(brain_id, action, inputs, context)
  │
  ▼
BrainRuntime.run(brain, …)
  │
  ├─ bus.publish("brain.request", …)
  ├─ logger.log("→ action")
  ├─ lifecycle: READY → BUSY
  │
  ├─ brain.execute(BrainRequest)          ← BaseBrain wraps brain.run()
  │    │
  │    ├─ start timer
  │    ├─ brain.run(BrainRequest)         ← the concrete brain
  │    ├─ on exception → BrainResponse(status="failed", errors=[…])
  │    ├─ fill in latency_ms metadata
  │    └─ return BrainResponse
  │
  ├─ metrics.record(brain_id, status, confidence, latency, error?)
  ├─ lifecycle.record_success() OR .record_failure()  ← auto-pause after N
  ├─ bus.publish("brain.response", …)
  ├─ logger.log("← status")
  ├─ lifecycle: BUSY → READY
  │
  ▼
BrainResponse
```

Every step is guarded — a brain crashing NEVER escapes as an
exception. The framework returns a valid `BrainResponse(status="failed")`
and continues serving other brains.

---

## 8. REST endpoints (15 new · additive)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/brains` | List all brains with state + stats. |
| GET | `/api/brains/{brain_id}` | Single brain status. |
| POST | `/api/brains/discover` | Run filesystem discovery + auto-load new brains. |
| POST | `/api/brains/{brain_id}/pause` | Move brain to PAUSED. |
| POST | `/api/brains/{brain_id}/resume` | Move brain to READY. |
| POST | `/api/brains/{brain_id}/execute` | Direct sync call. |
| POST | `/api/brains/{brain_id}/submit` | Enqueue for scheduler. |
| GET | `/api/brains/queue` | Queue snapshot. |
| POST | `/api/brains/queue/drain` | Drain queue (`?max_tasks=N`). |
| POST | `/api/brains/collaborate` | Multi-brain fan-out. |
| GET | `/api/brains/logs/tail` | Log ring buffer. |
| GET | `/api/brains/bus/tail` | Bus message ring buffer. |
| GET | `/api/brains/diagnostics` | Aggregated diagnostics. |
| GET | `/api/brains/monitoring` | Alerts + window summary. |
| GET | `/api/brains/metrics/{brain_id}` | Per-brain rolling stats. |

Nothing else in the API surface changes: V1 (42), AI Runtime (10),
Executive (11), Brain Framework (15) = **78 endpoints** total, all live.

---

## 9. Test coverage

`backend/tests/test_brain_framework.py` — **39 tests, all passing**,
covering every subsystem:

* BaseBrain + NullBrain (3)
* Registry + executive mirroring (4)
* Discovery + Loader (1)
* Lifecycle transitions + auto-pause + CapabilityEngine (4)
* CommunicationBus + ConflictResolver + Collaboration (4)
* Priority + Queue + Scheduler (3)
* SharedMemory + ToolManager (2)
* Metrics + Runtime (2)
* Manager end-to-end (3)
* REST endpoints (13)

Combined suite: **286 passed**, **2 pre-existing Epic 3 test bugs
unchanged**, **1 skipped**. **Zero regressions**.

---

## 10. Interaction with the other layers

```
Executive Intelligence
    │
    │ selects a brain by capability →
    ▼
Executive default_brain_registry
    ▲
    │ mirrored from
    │
Brain Framework Registry ◄──── BrainManager
                                    │
       ┌────────────────────────────┼────────────────────────────┐
       ▼                            ▼                            ▼
  Discovery/Loader          Runtime + Scheduler          Communication/Collab
                                    │
       ┌────────────────────────────┼────────────────────────────┐
       ▼                            ▼                            ▼
   Metrics                    Lifecycle                     Diagnostics
                                    │
                    ┌───────────────┼───────────────┐
                    ▼               ▼               ▼
              SharedMemory     ContextManager   KnowledgeLayer
                    │               │               │
                    └───────────────┼───────────────┘
                                    ▼
                              AI Runtime  (optional)
                              (LLM, providers, prompts, memory)
```

* **Executive** stays the request boss.
* **Brain Framework** stays the brain host.
* **AI Runtime** stays the AI executor (called BY brains, never by the framework directly).

None of the three depend on each other's internals — they interact
through the small, published contracts (`Brain`, `BrainRequest`,
`BrainResponse`, `ChatRequest`, `ChatResponse`, `ExecutiveRequest`,
`ExecutiveResult`).

---

## 11. What's ready for the next phase

Everything the platform needs to host **any** specialised brain is now
live and idle. The next natural step — building the first specialised
brains (Company / Customer / Market / Sales / Content / Strategy /
Creative / Analytics / Learning …) — requires **zero framework
changes**. Each brain is one folder, one class, one registration.
