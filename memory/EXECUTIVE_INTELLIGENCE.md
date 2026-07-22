# Executive Intelligence — Production Documentation
### Marketing OS · Top-level Orchestrator

**Version:** 1.0  ·  **Status:** Production-Ready  ·  **Date:** 2026-01-15

The Executive Intelligence layer is Marketing OS's **chief executive**.
Every user request now flows through it first: it understands the
objective, sets a goal, assesses risk, builds a plan, chooses the
brains that will do the work, executes them in the right order,
evaluates quality, retries when quality is low, and approves the
final result before it reaches the caller.

Everything below reflects the code that ships in
`backend/executive/`. No aspirational features, no drafts.

---

## 1. Design principles

1. **Executive-first.** Any downstream layer (V1 orchestrator, V2 Task
   Engine, AI Runtime, future brains) can be invoked, but the Executive
   is the sole owner of the *lifecycle*: understanding → planning →
   execution → evaluation → approval → delivery.
2. **Brains are pluggable.** The Executive does not know what a brain
   does internally. It only calls
   `brain.execute(BrainRequest) → BrainResponse`. The concrete brains
   (Company, Customer, Market, Sales, Content, Strategy, …) will land
   in later phases; the Executive is ready for them today.
3. **Deterministic core.** Analyzers, planners, decision engine and
   quality scoring are pure Python. AI adds *inside* each brain, never
   in the Executive's control flow.
4. **Non-invasive.** V1 routes, V2 kernel, and AI Runtime endpoints are
   untouched. Executive Intelligence is a new package
   (`backend/executive/`) plus 11 new endpoints under `/api/executive/*`.

---

## 2. Package layout

```
backend/executive/
├── __init__.py            # Public API (63 symbols)
├── contracts.py           # All Pydantic contracts + enums
├── config.py              # ExecutiveSettings, env-driven
├── brain_interfaces.py    # Brain ABC + Registry + NullBrain (fallback)
├── analyzers.py           # TaskAnalyzer + GoalAnalyzer + RiskAnalyzer
├── planning.py            # StrategySelector + BrainSelector + PriorityManager
│                          # + WorkflowBuilder + ExecutionPlanner + PlanningEngine
├── decision.py            # DecisionEngine (5 decision types)
├── quality.py             # ResultEvaluator + QualityController
│                          # + RetryController + ApprovalEngine
├── context_assembly.py    # ContextAssembly (wires AI Runtime memory)
├── memory.py              # ExecutiveMemory + ExecutiveState +
│                          # ExecutiveSession + SessionManager
├── observability.py       # ExecutiveLogger + ExecutiveTimeline +
│                          # ExecutiveEvents + ExecutiveDiagnostics
└── engine.py              # ExecutiveEngine (facade + singleton)
```

---

## 3. The 25 components (map to code)

| # | Component | File · Class |
|---|-----------|-------|
| 1 | Executive Engine | `engine.py::ExecutiveEngine` |
| 2 | Decision Engine | `decision.py::DecisionEngine` |
| 3 | Task Analyzer | `analyzers.py::TaskAnalyzer` |
| 4 | Goal Analyzer | `analyzers.py::GoalAnalyzer` |
| 5 | Planning Engine | `planning.py::PlanningEngine` |
| 6 | Execution Planner | `planning.py::ExecutionPlanner` |
| 7 | Brain Selector | `planning.py::BrainSelector` |
| 8 | Workflow Builder | `planning.py::WorkflowBuilder` |
| 9 | Quality Controller | `quality.py::QualityController` |
| 10 | Result Evaluator | `quality.py::ResultEvaluator` |
| 11 | Retry Controller | `quality.py::RetryController` |
| 12 | Approval Engine | `quality.py::ApprovalEngine` |
| 13 | Priority Manager | `planning.py::PriorityManager` |
| 14 | Risk Analyzer | `analyzers.py::RiskAnalyzer` |
| 15 | Strategy Selector | `planning.py::StrategySelector` |
| 16 | Context Assembly | `context_assembly.py::ContextAssembly` |
| 17 | Executive Memory | `memory.py::ExecutiveMemory` |
| 18 | Executive State | `memory.py::ExecutiveState` |
| 19 | Executive Session | `memory.py::ExecutiveSession` + `SessionManager` |
| 20 | Executive Logger | `observability.py::ExecutiveLogger` |
| 21 | Executive Timeline | `observability.py::ExecutiveTimeline` |
| 22 | Executive Events | `observability.py::ExecutiveEvents` |
| 23 | Executive Diagnostics | `observability.py::ExecutiveDiagnostics` |
| 24 | Executive API | 11 endpoints in `server.py` under `/api/executive/*` |
| 25 | Executive Documentation | this file |

---

## 4. Configuration (`config.py`)

Every threshold is env-driven; reload with `reload_settings()`.

| Env var | Default | Purpose |
|---------|---------|---------|
| `EXECUTIVE_QUALITY_THRESHOLD` | `70.0` | Minimum quality to consider a run acceptable. |
| `EXECUTIVE_AUTO_APPROVE_THRESHOLD` | `85.0` | ≥ this → auto-approved (no human). |
| `EXECUTIVE_REJECT_THRESHOLD` | `40.0` | < this → auto-rejected. |
| `EXECUTIVE_MAX_RETRIES` | `2` | Retry loops on low quality. |
| `EXECUTIVE_RETRY_QUALITY` | `60.0` | Quality below which retry kicks in. |
| `EXECUTIVE_MAX_PLAN_STEPS` | `8` | Cap on ExecutionPlan steps. |
| `EXECUTIVE_DEFAULT_STRATEGY` | `standard` | Strategy fallback. |
| `EXECUTIVE_LOGS_MAX` | `1000` | Ring-buffer capacity. |
| `EXECUTIVE_EVENTS_MAX` | `2000` | Event bus capacity. |
| `EXECUTIVE_SESSION_TTL` | `3600` | Session TTL (s). |
| `EXECUTIVE_MEMORY_PREFIX` | `executive:` | Memory-scope prefix. |
| `EXECUTIVE_REQUIRE_APPROVAL_HIGH_RISK` | `true` | Force human review on HIGH/CRITICAL risk. |
| `EXECUTIVE_DRY_RUN_DEFAULT` | `false` | Global dry-run switch. |
| `EXECUTIVE_PERSIST_SESSIONS` | `true` | Session persistence flag. |

---

## 5. Lifecycle (one request)

```
POST /api/executive/execute { objective, context, constraints, session_id, dry_run }
     │
     ▼
ExecutiveEngine.execute(request)
     │
     ├─ RECEIVED    → ExecutiveState + TimelineEvent
     ├─ ANALYZING   → TaskAnalyzer → GoalAnalyzer → RiskAnalyzer
     │                 (deterministic rule-based)
     ├─ PLANNING    → PlanningEngine
     │                 StrategySelector → BrainSelector → WorkflowBuilder
     │                 → ExecutionPlanner (steps + dependencies + priorities)
     │                 → ExecutionPlan
     ├─ [decision]  DecisionEngine.should_execute()
     │              · dry_run=true         → skip execution, return plan
     │              · risk=CRITICAL        → REJECTED
     │              · plan empty           → REJECTED
     │              · else                 → proceed
     │
     ├─ EXECUTING   → for each step in plan.steps:
     │                 ContextAssembly.assemble(...)   ← memory + prior outputs
     │                 BrainRequest → brain.execute()  ← isolated (try/except)
     │                 dependency guard: skip if any dep failed
     │                 StepResult (status/output/confidence/errors/latency)
     │                 timeline + events published per step
     │
     ├─ EVALUATING  → QualityController.evaluate(steps)
     │                 per-step ResultEvaluator (confidence 50% + status 25%
     │                 + output 15% + errors 10%) → QualityReport
     │
     ├─ [decision]  DecisionEngine.should_retry(quality, attempts)
     │              yes → back to EXECUTING (attempt++)
     │              no  → continue
     │
     ├─ AWAITING_APPROVAL → ApprovalEngine.approve(quality, risk, steps)
     │                       · quality < reject_threshold  → REJECTED
     │                       · risk=HIGH  → NEEDS_REVIEW
     │                       · quality ≥ auto_approve      → AUTO_APPROVED
     │                       · quality ≥ threshold         → APPROVED
     │                       · else                        → NEEDS_REVIEW
     │
     ├─ [decision]  DecisionEngine.terminal_status(...)
     │              → COMPLETED / NEEDS_REVIEW / REJECTED / FAILED
     │
     └─ FINALIZE    → aggregate output, capture timeline + events,
                      persist to run store + session + long-term memory
```

Every phase transition writes a `TimelineEvent`, an `AILogs` entry, and
one or more `ExecutiveEvent`s on the global bus.

---

## 6. Brain contract

```python
class Brain(ABC):
    def __init__(self, metadata: BrainMetadata): ...
    def execute(self, request: BrainRequest) -> BrainResponse: ...
```

* `BrainMetadata` declares `id`, `name`, `specialty`, `capabilities[]`,
  `supported_actions[]`, `keywords[]`, `confidence_baseline`, `tags[]`.
* `BrainRequest` gives the brain the assembled context, the objective,
  the action to perform, and the step_id.
* `BrainResponse` returns status (`completed`/`failed`/`needs_review`/
  `skipped`), output dict, confidence 0..1, reasoning[], errors[].

The registry ships with a single `NullBrain` (fallback) so the entire
Executive pipeline is exercisable end-to-end **today**, before any real
brain lands. Register a real brain later with:

```python
from executive import default_brain_registry
default_brain_registry().register(MyCustomerBrain())
```

The `BrainSelector` will resolve capabilities to concrete brains
automatically (by id → by declared capability → by keyword → fallback).

---

## 7. Strategies (`StrategyId`)

| Strategy | When | Effect |
|----------|------|--------|
| `FAST_TRACK` | complexity < 0.25 and one capability | One step, priority P0. |
| `STANDARD` | default | Linear multi-brain flow. |
| `DEEP_RESEARCH` | research/analysis + complexity > 0.5 | Adds a `review` validation step. |
| `CREATIVE_FIRST` | category=CREATIVE | Puts creative-tagged brains first. |
| `CONSERVATIVE` | risk ≥ HIGH | Lower priorities, tighter approval. |

Explicit override: pass `request.metadata["strategy"] = "fast_track"`.

---

## 8. Decision Engine (5 decisions)

```python
DecisionEngine.should_execute(plan, risk, request)  # run vs dry-run vs abort
DecisionEngine.should_retry(quality, attempts)      # loop control
DecisionEngine.approve(quality, risk, steps)        # → ApprovalDecision
DecisionEngine.terminal_status(approval, quality,   # → ExecutiveStatus
                                steps, errors)
DecisionEngine.final_message(status, approval,      # → user-facing message
                              quality)
```

All 5 rules are unit-tested independently — see
`tests/test_executive_intelligence.py::test_should_*` and
`::test_approve_*`.

---

## 9. Quality scoring formula

Each step's score (0..100) is computed by `ResultEvaluator`:

```
score = confidence * 50            # weight of brain-declared confidence
       + status_weight             # 25 completed | 15 needs_review | 5 skipped
       + (output_present ? 15 : 0)
       + (errors_empty ? 10 : 0)
```

`QualityController` averages the per-step scores into `overall_score`
and marks `meets_threshold = overall ≥ EXECUTIVE_QUALITY_THRESHOLD`.
Retry kicks in when `overall < EXECUTIVE_RETRY_QUALITY`.

---

## 10. Observability

* **`ExecutiveLogger`** — one structured entry per phase transition
  (`request_id`, `phase`, `level`, `message`, `details`).
* **`ExecutiveTimeline`** — per-run ordered list of TimelineEvents
  (returned inside every `ExecutiveResult`).
* **`ExecutiveEvents`** — global event bus + ring buffer. Publishes
  `analysis.completed`, `plan.built`, `step.completed`, `step.failed`,
  `quality.evaluated`, `approval.decided`. Subscribers can plug in via
  `events.subscribe(callback)`.
* **`ExecutiveDiagnostics`** — read-only aggregator behind
  `/api/executive/diagnostics`.

---

## 11. Memory & sessions

* **`ExecutiveMemory`** — long-term key/value memory. Uses
  `ai_runtime.MemoryContext` when available (Mongo-backed), else
  in-process. Scope is always prefixed with `executive:`.
* **`ExecutiveState`** — mutable per-run state (status, current step,
  attempts, notes).
* **`ExecutiveSession`** — bounded ring buffer of recent
  `ExecutiveResult`s per `session_id`. Plus a session-scoped context bag
  for cross-run signalling.
* **`SessionManager`** — process-wide, LRU-bounded map of sessions.

Learnings recorded automatically at the end of every run:

```
memory.put("runs", run_id, {status, confidence, final_message},
           tags=[status])
context.snapshot_learning(request, "run:<id>", value)
```

---

## 12. REST endpoints (11 new · additive)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/executive/execute` | Full lifecycle → `ExecutiveResult`. |
| POST | `/api/executive/plan` | Plan-only (dry run) — no brain calls. |
| GET | `/api/executive/runs` | Recent runs (`?limit=`). |
| GET | `/api/executive/runs/{run_id}` | One run detail. |
| POST | `/api/executive/runs/{run_id}/approve` | Human override on NEEDS_REVIEW. |
| GET | `/api/executive/brains` | Registered brains metadata. |
| GET | `/api/executive/diagnostics` | Everything the Executive knows. |
| GET | `/api/executive/logs` | Log ring buffer (`?limit=&request_id=&level=`). |
| GET | `/api/executive/events` | Event ring buffer (`?limit=&kind=`). |
| GET | `/api/executive/sessions` | Session list snapshots. |
| GET | `/api/executive/sessions/{id}/runs` | Runs recorded on a session. |

None of the V1 endpoints, V2 kernel endpoints, or AI Runtime endpoints
were modified.

---

## 13. Test coverage

`backend/tests/test_executive_intelligence.py` — **51 tests, all
passing**, covering:

* Analyzers (5)
* Brain interfaces & registry (4)
* Planning (7)
* Decision engine (8)
* Quality subsystem (5)
* Memory + Session (2)
* Observability (2)
* Engine end-to-end (6)
* REST endpoints (12)

Combined with the rest of the suite: **247 tests passing**, **2
pre-existing Epic 3 test bugs unchanged**, **1 skipped**. Zero
regressions.

---

## 14. What's ready for the next phase

The Executive is now the **single mandatory entry-point** for every new
request. To bring the platform closer to full Marketing OS behaviour,
the next phase is purely additive: **build the real brains**.

For each brain (Company / Customer / Market / Sales / Content /
Strategy / Analytics / Learning / …):

```python
class CustomerBrain(Brain):
    def __init__(self):
        super().__init__(BrainMetadata(
            id="customer_intelligence", name="Customer Brain",
            specialty="customer intelligence",
            capabilities=[BrainCapability(id="customer_intelligence")],
            supported_actions=["analyze", "review"],
            confidence_baseline=0.85,
        ))
        self._runtime = ai_runtime.get_runtime()  # optional

    def execute(self, request: BrainRequest) -> BrainResponse:
        # 1. Build prompt using ai_runtime.prompt_registry.
        # 2. Call runtime.chat(...) with a real provider.
        # 3. Extract structured output, compute confidence, return.
        ...

default_brain_registry().register(CustomerBrain())
```

That is the entire contract. The Executive will:
* select this brain automatically for `customer_intelligence`
  capabilities,
* pass it a fully-assembled context (goal + task + risk + prior outputs
  + memory),
* time it, evaluate it, retry if needed, approve it, and record it in
  the ledger — with zero further plumbing.
