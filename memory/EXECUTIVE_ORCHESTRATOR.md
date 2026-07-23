# Executive Orchestrator — Real Multi-Brain Collaboration

**Type:** Coordination layer
**Status:** Active
**Depends on:** `brain_framework`, `executive`, `ai_runtime`
**Does NOT modify:** any knowledge file, `company_brain`, `markdown_brain`.
**Extends (backward-compatible):** `brain_framework.communication.CollaborationEngine`
adds an opt-in `parallel` execution mode. Default behaviour unchanged.

---

## 1. What was delivered

The framework now behaves like a true orchestrator: given any complex objective,
Executive analyses it, **auto-selects** the right brains, **plans dependency waves**,
runs each wave through the **existing** `CollaborationEngine` (in parallel where safe,
sequential where dependencies require), merges every brain's output, unifies sources,
detects conflicts and produces a **single Executive Report** — with a full timeline
and per-brain + final confidence scores.

Zero new brain was created. Zero knowledge file was touched. Zero API was broken.

---

## 2. Package layout

```
backend/executive_orchestrator/
├── __init__.py             # public surface
├── contracts.py            # OrchestrationRequest / Report / TimelineEvent / …
├── selector.py             # BrainSelector (rule-based, no LLM)
├── dependency_planner.py   # DependencyPlanner + DEFAULT_DEPENDENCIES
├── synthesizer.py          # ReportSynthesizer (AI Runtime for narrative)
└── orchestrator.py         # ExecutiveOrchestrator (single facade)

backend/tests/
└── test_executive_orchestrator.py   # 25 integration tests
```

Framework enhancement (single small change):
- `brain_framework/contracts.py`: `CollaborationRequest` gains `parallel: bool = False`
  and `max_workers: Optional[int] = None` (defaults preserve legacy behaviour).
- `brain_framework/communication.py`: `CollaborationEngine.collaborate()` routes
  to a new `_execute_parallel()` when `parallel=True` (uses `ThreadPoolExecutor`,
  preserves participant order, reports failures individually). Sequential path
  unchanged.

Server hook (additive):
- `POST /api/executive/orchestrate` — end-to-end orchestration.
- `GET  /api/executive/orchestrate/dependencies` — dependency graph.

---

## 3. Request lifecycle

```
POST /api/executive/orchestrate
     │
     ▼
┌────────────────── ExecutiveOrchestrator ──────────────────┐
│ 1. TaskAnalyzer + RiskAnalyzer (existing)                 │
│      → AnalyzedTask (category, intent, complexity, risk) │
│                                                           │
│ 2. BrainSelector                                          │
│      → BrainSelection[] (scored, ranked, capped)         │
│                                                           │
│ 3. DependencyPlanner                                      │
│      → ExecutionWave[] (parallel waves + sequential ones) │
│                                                           │
│ 4. For each wave:                                         │
│      BrainManager.collaborate(                            │
│         CollaborationRequest(participants=wave.brain_ids, │
│                              parallel=wave.parallel))     │
│         └─ delegates to existing CollaborationEngine      │
│                                                           │
│ 5. Roll-up per brain: status, confidence, latency,        │
│    sources.                                               │
│                                                           │
│ 6. ReportSynthesizer                                      │
│      · unifies sources (dedupe + cited_by)               │
│      · detects conflicts (action mismatch, conf spread)  │
│      · calls AI Runtime for narrative summary            │
│      · computes final_confidence (0.7 * avg + 0.3 * ok/total)│
│                                                           │
│ 7. Emit OrchestrationReport with full timeline           │
└──────────────────────── ← Report ─────────────────────────┘
```

Every step publishes a `TimelineEvent` (`start`, `analysis`, `selection`,
`plan_waves`, `wave_end`, `synthesis`, `done`, or `error`).

---

## 4. Auto brain-selection

`BrainSelector` scores each registered brain against the analysed task:

| Signal | Contribution |
|---|---|
| Task category → curated shortlist | up to +0.5 (position-weighted) |
| Keyword overlap (task ↔ brain metadata) | up to +0.5 |
| Priority filter | P0/P1/P2 by default |
| `include_brains` | force-includes (marked with `force_include` reason) |
| `exclude_brains` | hard drops (marked with `force_exclude`) |
| `max_brains` | ceiling applied to included brains |

Category preferences (declarative table in `selector.py`):

| Category | Preferred brains |
|---|---|
| `analysis` | market, customer, company |
| `strategy` | executive, market, customer, content, sales |
| `content` | content, customer, company |
| `campaign` | sales, content, customer, market |
| `creative` | content, company |
| `operations` | production, company |
| `research` | market, customer |
| `advisory` | executive, company, sales, market |

---

## 5. Dependency graph (`DEFAULT_DEPENDENCIES`)

Declared once at framework level; every brain only lands in a wave after all its
selected prerequisites have finished. Cycles collapse to a final sequential wave.

```python
{
  "company_brain":     [],
  "customer_brain":    [],
  "market_brain":      [],
  "content_brain":     ["company_brain", "customer_brain", "market_brain"],
  "sales_brain":       ["company_brain", "customer_brain", "market_brain"],
  "production_brain":  ["company_brain"],
  "executive_brain":   ["company_brain", "customer_brain", "market_brain",
                        "content_brain", "sales_brain", "production_brain"],
}
```

Live example (`objective="حلّل شرائح العملاء وتموضع الشركة واقترح مقاربة محتوى"`):

```
selected = [content_brain, customer_brain, company_brain]
waves    = [
  wave 0: [customer_brain, company_brain]   parallel=True
  wave 1: [content_brain]                    parallel=False
]
```

---

## 6. Report contents

`OrchestrationReport` (Pydantic) carries everything the caller needs:

| Field | Meaning |
|---|---|
| `task_category`, `task_intent`, `risk_level`, `required_capabilities` | Analyser output. |
| `selections[]` | Every considered brain + score + reasons + included flag. |
| `selected_brains[]` | Final list actually executed. |
| `waves[]` + `wave_results[]` | Plan + observed execution (with per-wave duration, winner, conflicts). |
| `per_brain_confidence`, `per_brain_status`, `per_brain_latency_ms`, `per_brain_sources` | Roll-up by brain id. |
| `merged_output` | Compact per-brain summary (deduplicated). |
| `unified_sources[]` | `document_key` + `cited_by[brain_id]`. Deduplicated across brains. |
| `conflicts[]` | `action_mismatch`, `confidence_spread`, plus whatever the resolver flagged. |
| `executive_summary` | Narrative report — synthesized by AI Runtime if available. |
| `final_confidence` | `0.7·avg(confidences) + 0.3·(successful/total)`. |
| `synthesis_used_ai`, `synthesis_provider`, `synthesis_model` | Provenance of the narrative. |
| `timeline[]` | Ordered `TimelineEvent`s. |
| `reasoning[]`, `errors[]`, `started_at`, `finished_at`, `duration_ms` | Observability. |

---

## 7. HTTP surface

| Method + Path | Purpose |
|---|---|
| `POST /api/executive/orchestrate` | Run full multi-brain orchestration. Body accepts `objective`, `action`, `context`, `inputs`, `include_brains`, `exclude_brains`, `max_brains`, `force_sequential`, `require_synthesis`. |
| `GET  /api/executive/orchestrate/dependencies` | Return the default dependency graph. |

Existing endpoints (`/api/brains/*`, `/api/company_brain/*`, `/api/markdown_brains/*`,
`/api/executive/*`) are untouched.

---

## 8. Testing

`backend/tests/test_executive_orchestrator.py` — **25 integration tests, all passing**:

* `TestCollaborationEngineParallel` — 3 tests: parallel is >2× faster than sequential;
  participant order preserved across threads; `first_success` still short-circuits.
* `TestDependencyPlanner` — 6 tests: independent brains share one wave; dependants land in a later wave;
  `executive_brain` always last; `force_sequential`; cycle collapse; unknown deps dropped.
* `TestBrainSelector` — 3 tests: category-driven shortlist; force include/exclude respected; `max_brains` cap.
* `TestSynthesizerDeterministic` — 3 tests: source unification with `cited_by`; confidence-spread conflict; success-ratio weighting.
* `TestOrchestratorIntegration` — 6 tests: full lifecycle; parallel waves; `force_sequential`; include/exclude; empty selection → error report; AI Runtime path exercised.
* `TestOrchestrateAPI` — 4 tests: 400 on missing objective; end-to-end report shape; dependencies endpoint; **backwards-compat regression on `/api/brains/collaborate`**.

Full suite: **386 passed**, only 2 pre-existing failures (`test_provider_runtime.py`) unrelated.

Run:

```bash
cd /app/backend && python -m pytest tests/test_executive_orchestrator.py -v
```

---

## 9. Non-goals & guardrails

* **No new brain.** The orchestrator is a coordinator; the participating brains are the ones already registered.
* **No knowledge writes.** Nothing under `knowledge/` is modified — read-only.
* **No mocks.** Tests either use real registered brains or a `_RecordingProvider` — a real implementation of the `BaseAIProvider` contract used solely to observe AI Runtime interactions.
* **No API break.** `CollaborationRequest.parallel` defaults to `False`; the existing sequential path is byte-for-byte the same code as before.
* **No re-implementation.** Parallel execution is a new branch inside the existing `CollaborationEngine` — no shadow orchestrator, no duplicated fan-out logic.
