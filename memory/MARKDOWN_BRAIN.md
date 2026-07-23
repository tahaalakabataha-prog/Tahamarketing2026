# Markdown-Driven Brain Framework

**Type:** Reusable domain-brain framework
**Status:** Active
**Depends on:** `brain_framework`, `executive`, `ai_runtime`
**Does NOT modify:** `company_brain`, `knowledge/*`, any existing layer

---

## 1. Purpose

Extract every reusable component that made `CompanyBrain` work — Loader, Index, Context Builder, Prompt Builder, Runtime Integration, Registration, API — into a generic framework so that **adding a new domain brain becomes a one-line call**:

```python
register_brain_from_markdown("customer-brain.md")
register_brain_from_markdown("market-brain.md")
register_brain_from_markdown("sales-brain.md")
# … and so on
```

The framework is fully driven by:
* A `.md` **spec file** in `knowledge/brains/` (unchanged, read-only).
* A `BrainConfig` — either supplied by the caller or pulled from the built-in catalogue.

No code duplication, no mocks, no changes to the existing `CompanyBrain` package.

---

## 2. Package layout

```
backend/markdown_brain/
├── __init__.py       # public surface
├── config.py         # BrainConfig + default system-prompt template
├── loader.py         # MarkdownKnowledgeLoader + KnowledgeBundle + LoadedDocument
├── index.py          # MarkdownKnowledgeIndex + KnowledgeSection
├── context.py        # MarkdownContextBuilder + RequestContext
├── prompts.py        # MarkdownPromptBuilder + BuiltPrompt
├── brain.py          # MarkdownDrivenBrain (BaseBrain subclass)
├── catalog.py        # KNOWN_BRAINS + catalog_config_for()
└── registry.py       # register_brain_from_markdown / register_all_brains_from_directory

backend/tests/
└── test_markdown_brain.py   # 40 tests

memory/
└── MARKDOWN_BRAIN.md        # this document
```

Boot wiring lives in `server.py` — it calls `register_all_brains_from_directory(...)` at startup, skipping `company-brain.md` (which is still owned by the `company_brain` package).

---

## 3. Extracted layers

Each of the 10 items requested by the user is a **first-class module** inside `markdown_brain/`:

| Layer | Module | Notes |
|---|---|---|
| **Base Class** | `MarkdownDrivenBrain` (`brain.py`) | Subclass of `brain_framework.BaseBrain`. Owns the full request pipeline. |
| **Loader** | `MarkdownKnowledgeLoader` (`loader.py`) | Reads the spec + supporting docs. Understands both `knowledge/…/foo.md` full paths and bare `foo.md` filenames. Path escapes rejected. |
| **Index** | `MarkdownKnowledgeIndex` (`index.py`) | Splits markdown by `#`/`##`, numbered headers and `---`. Arabic-safe tokenisation. Keyword search with optional `priority_boost`. |
| **Context Builder** | `MarkdownContextBuilder` (`context.py`) | Blends question, topics, focus documents and action-driven fallback seeds. |
| **Prompt Builder** | `MarkdownPromptBuilder` (`prompts.py`) | Deterministic prompt assembly. Default template + per-brain override. |
| **Runtime Integration** | inside `MarkdownDrivenBrain.run` | Calls the real `ai_runtime.get_runtime().chat(...)`. Provider errors surfaced as `status="failed"` (never invented). |
| **Registration** | `register_brain_from_markdown` (`registry.py`) | Idempotent single-brain installer. |
| **API** | 6 endpoints under `/api/markdown_brains/*` (`server.py`) | Generic — one URL pattern serves every registered brain. |
| **Tests** | `tests/test_markdown_brain.py` | 40 tests covering every layer + REST surface. |
| **Configuration** | `BrainConfig` + `KNOWN_BRAINS` catalogue | Declarative — no code changes needed to add a brain. |

---

## 4. Catalogue of brains registered on boot

The `KNOWN_BRAINS` catalogue in `markdown_brain/catalog.py` maps every spec file already sitting in `knowledge/brains/` to a curated `BrainConfig`:

| Spec file | Brain ID | Priority | Sections indexed | Supporting docs discovered |
|---|---|---|---|---|
| `customer-brain.md` | `customer_brain` | P1 | 171 | `company-profile`, `services-catalog`, `target-customers` |
| `market-brain.md` | `market_brain` | P1 | 164 | `company-profile`, `competitors`, `seasons`, `customer-brain` |
| `content-brain.md` | `content_brain` | P1 | 235 | `master-system-prompt`, `company-profile`, `services-catalog`, `customer-brain`, `market-brain` |
| `sales-brain.md` | `sales_brain` | P1 | 236 | `master-system-prompt`, `company-profile`, `services-catalog`, `customer-brain`, `market-brain` |
| `production-brain.md` | `production_brain` | P1 | 178 | `company-profile`, `services-catalog`, `master-system-prompt` |
| `executive-brain.md` | `executive_brain` | P0 | 37 | (spec-only — its references are generic) |

Adding a new brain is now:

```python
# In catalog.py
KnownBrainEntry(
    spec_filename="strategy-brain.md",
    brain_id="strategy_brain",
    name="Strategy Brain",
    specialty="…",
    priority=BrainPriorityTier.P0,
    capabilities=[…],
    keywords=[…],
    tags=[…],
),
```

or, without touching any code:

```python
register_brain_from_markdown("strategy-brain.md")   # synthesises a minimal config
```

---

## 5. API surface

Generic endpoints (one URL family for every markdown-driven brain):

| Method + Path | Purpose |
|---|---|
| `GET  /api/markdown_brains` | Catalogue + all currently registered brains. |
| `GET  /api/markdown_brains/{brain_id}/knowledge` | Loaded spec + docs + `sections_indexed`. |
| `GET  /api/markdown_brains/{brain_id}/knowledge/sections` | Filterable per-section listing. |
| `GET  /api/markdown_brains/{brain_id}/search` | Keyword search in this brain's knowledge. |
| `POST /api/markdown_brains/{brain_id}/ask` | Execute the brain (real LLM path). |
| `POST /api/markdown_brains/{brain_id}/reload` | Re-read the brain's knowledge from disk. |

The existing framework endpoints (`/api/brains/…`, `/api/brains/{brain_id}/execute`, etc.) also work with every new brain out of the box — the markdown-driven brains are just regular `BaseBrain` instances.

`CompanyBrain`'s dedicated `/api/company_brain/*` endpoints stay **unchanged and fully functional** — the two systems coexist.

---

## 6. Coexistence with `CompanyBrain`

The user's constraint was explicit: **do not modify CompanyBrain**. This document (and the test suite) verify that constraint:

* `company_brain/` package is untouched (verified by `TestCoexistenceWithCompanyBrain`).
* `CompanyBrain` remains a subclass of `BaseBrain` (**not** of `MarkdownDrivenBrain`).
* All 35 CompanyBrain tests still pass.
* `/api/company_brain/*` endpoints still respond identically.

The two systems produce structurally-equivalent responses (same sources, same `BrainResponse` shape, same integration with Executive) — but their code paths are independent. `CompanyBrain` is the canonical reference; every new brain built via the framework mirrors its behaviour by construction.

---

## 7. Testing

`backend/tests/test_markdown_brain.py` — **40 tests, all passing**:

* `TestGenericLoader` — spec + full paths + bare paths + defaults + missing files + path escape.
* `TestGenericIndex` — indexing, priority boost, document filter.
* `TestGenericContextBuilder` — question / topic / focus / fallback.
* `TestGenericPromptBuilder` — default rules, override, citation markers.
* `TestMarkdownDrivenBrain` — search short-circuit, LLM path, error path, reload, unsupported action, source dedup.
* `TestRegistryHelpers` — single register, idempotency, bulk register, skip list, synthesised config, unregister, catalog lookup.
* `TestExecutiveMirroring` — every registered brain visible in Executive's registry.
* `TestCoexistenceWithCompanyBrain` — CompanyBrain untouched and still working.
* `TestMarkdownBrainAPI` — all 6 endpoints, incl. filters and 404 handling.

Full backend suite: **361 passed**, only 2 pre-existing failures in `test_provider_runtime.py` (unrelated tech debt, documented).

Run:

```bash
cd /app/backend && python -m pytest tests/test_markdown_brain.py -v
```

---

## 8. Non-goals & guardrails

* **No knowledge editing.** Loader is read-only. `reload` re-reads from disk without writing.
* **No mocks in production code.** Tests use a `RecordingProvider` — a real implementation of the `BaseAIProvider` contract used solely to observe the AI Runtime path deterministically. Nothing under `backend/markdown_brain/*` imports test helpers.
* **No modifications to `company_brain/`, `brain_framework/`, `executive/` or `ai_runtime/`.** The framework hooks into their public registration surfaces only.
* **No API break.** Every existing endpoint (`/api/brains/*`, `/api/company_brain/*`, `/api/executive/*`) works unchanged.
