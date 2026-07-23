# Company Brain — Production Execution Layer

**Type:** Core Brain (P0)
**Status:** Active
**Knowledge source:** `knowledge/brains/company-brain.md` (spec) + `knowledge/company/*.md` (supporting)
**Runtime:** `brain_framework` → `executive` mirror → `ai_runtime` (real providers, no mocks)

---

## 1. What was delivered

The CompanyBrain is now a **runnable domain brain** on top of the existing Marketing OS. It turns the pre-existing knowledge file `knowledge/brains/company-brain.md` and its declared supporting documents (`company-profile.md`, `brand-voice.md`, `pricing-policy.md`, `quality-policy.md`, `company-story.md`) into a live brain that:

1. Loads knowledge from disk (read-only).
2. Indexes it into ~170+ searchable sections.
3. Builds dynamic context per request.
4. Builds a grounded prompt with citation rules.
5. Calls the AI Runtime (real provider execution).
6. Returns a `BrainResponse` with sources, confidence and traceable reasoning.

No knowledge files were created, modified, or rewritten. No mock objects live in production code — every dependency is a real object (`AIRuntime`, `BrainFramework.registry`, `BrainManager`, `ExecutiveRegistry`).

---

## 2. Files added (only new files, zero touches to knowledge)

```
backend/company_brain/
├── __init__.py           # public surface
├── loader.py             # CompanyKnowledgeLoader + KnowledgeBundle
├── index.py              # CompanyKnowledgeIndex + KnowledgeSection
├── context.py            # CompanyContextBuilder + CompanyContext
├── prompts.py            # CompanyPromptBuilder + SYSTEM_PROMPT_AR
├── brain.py              # CompanyBrain (BaseBrain subclass)
└── registration.py       # register_company_brain / default_brain
backend/tests/
└── test_company_brain.py # 35 tests, all passing
memory/
└── COMPANY_BRAIN.md      # this document
```

Additionally, `backend/server.py` was patched additively:
- Imported `company_brain` symbols.
- Registered the brain on boot: `register_company_brain(_brain_manager)`.
- Added `/api/company_brain/*` endpoints (see §5).

No existing module was modified beyond these two hooks.

---

## 3. Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                       CompanyBrain                            │
│                                                               │
│  ┌────────────┐   ┌────────────┐   ┌────────────┐            │
│  │  Loader    │──▶│   Index    │──▶│  Context   │            │
│  │ (MD files) │   │ (sections) │   │  Builder   │            │
│  └────────────┘   └────────────┘   └─────┬──────┘            │
│                                          │                    │
│                                          ▼                    │
│                                    ┌────────────┐            │
│                                    │  Prompt    │            │
│                                    │  Builder   │            │
│                                    └─────┬──────┘            │
│                                          │                    │
│                                          ▼                    │
│                                    ┌────────────┐            │
│                                    │AI Runtime  │            │
│                                    │ .chat()    │            │
│                                    └─────┬──────┘            │
│                                          │                    │
│                                          ▼                    │
│                                   BrainResponse               │
│                            (answer, sources, confidence)      │
└───────────────────────────────────────────────────────────────┘
        registered into ▼
   Brain Framework  ───►  Executive Registry (mirrored)
```

### Component roles

| Component | Responsibility |
|-----------|---------------|
| `CompanyKnowledgeLoader` | Reads `company-brain.md` and every supporting file declared in the spec (plus a safe default set). Missing files are tolerated. Path escapes rejected. |
| `CompanyKnowledgeIndex` | Splits markdown into `KnowledgeSection`s (`#`/`##`, numbered headers, `---` separators). Provides Arabic-safe keyword search with document priority boost. |
| `CompanyContextBuilder` | Per-request context assembler. Blends question, topics, focus documents and action-driven fallback topics. |
| `CompanyPromptBuilder` | Deterministic prompt assembly. Injects operating rules (no invention, source citation in `[document_key]` brackets, quality-first). |
| `CompanyBrain` | `BaseBrain` subclass. Owns the pipeline and returns a valid `BrainResponse` even when the provider errors. |
| `register_company_brain` | Boot-time installer into `BrainManager` (idempotent). Mirroring into Executive is automatic via `brain_framework.registry`. |

---

## 4. Supported actions

The brain accepts any of the following `action` values on a `BrainRequest`:

| Action | Behaviour |
|--------|-----------|
| `answer` | Answer a question grounded in the loaded knowledge. |
| `describe` | Formal description of the company or a subject. |
| `identity` | Vision / mission / values / positioning digest. |
| `verify_alignment` | Check a proposal against company values. |
| `provide_context` | Structured company grounding for another brain. |
| `search` | **Bypasses the LLM.** Returns top matching sections. |
| `analyze`, `generate`, `review`, `any` | Grounded analysis / generation / review. |

Unknown actions fall back to `answer` to remain forward-compatible with future integrators.

---

## 5. HTTP surface (all under `/api/company_brain/*`)

| Method + Path | Purpose |
|---------------|---------|
| `GET  /api/company_brain/status` | Framework status (state, priority, stats). |
| `GET  /api/company_brain/knowledge` | Loaded spec + documents + `sections_indexed`. |
| `GET  /api/company_brain/knowledge/sources` | Per-file listing (spec + supporting + missing). |
| `GET  /api/company_brain/knowledge/sections` | Indexed sections (`?document_key=` filter, `?limit=`). |
| `GET  /api/company_brain/search` | Keyword search: `?q=…&limit=…&documents=…`. |
| `POST /api/company_brain/ask` | Executes the brain. Body: `{action, inputs, context}`. |
| `POST /api/company_brain/reload` | Re-reads knowledge from disk (read-only). |

Existing brain-framework endpoints (`/api/brains/…`) also work with `brain_id="company_brain"` — including `/api/brains/company_brain/execute` and `/pause`, `/resume`, `/metrics/…`.

---

## 6. Operating rules enforced by the prompt

The `SYSTEM_PROMPT_AR` mirrors the working rules declared in `company-brain.md`:

1. الحقيقة أهم من التوقع — لا تخترع أي معلومة.
2. إذا كانت المعلومة غير متوفرة، صرِّح بذلك واقترح رفع الأمر إلى Executive Brain.
3. التزم بهوية الشركة، قيمها، تموضعها السوقي وصوت العلامة.
4. الشركة شريك تسويقي وليست مطبعة فقط.
5. عند وجود تعارض بين الوثائق، أشر إلى التعارض.
6. استشهد بمصادرك عبر مفاتيح الوثائق بين قوسين مربعين، مثل `[company-profile]`.

Every user message ends with an *"استند إلى المعرفة أدناه"* section that lists exactly the excerpts the model is allowed to use — no other knowledge is provided to the prompt.

---

## 7. Registration & discovery

* On boot, `server.py` calls `register_company_brain(_brain_manager)`.
* The `BrainManager` registers the brain into its registry which — by design — mirrors registrations into `executive.default_brain_registry()`, so the brain becomes discoverable by `BrainSelector` and by Executive planning without additional wiring.
* `default_brain()` returns the process-wide singleton for direct callers.
* Registration is idempotent — calling again returns the existing instance.

---

## 8. Testing

`backend/tests/test_company_brain.py` covers:

* Loader: spec loading, supporting docs, missing files, path-escape rejection, merged sources with no duplicates.
* Index: heading parsing, keyword search with document filter, sections-of scoping.
* Context Builder: question-driven, topic-driven, focus-document scoping, empty-result fallback.
* Prompt Builder: system rules present, citation markers present, safe rendering for empty context.
* CompanyBrain: P0 metadata, all core capabilities exposed, `search` never calls LLM, `answer` calls the AI Runtime with the grounded prompt, provider errors surfaced as `status="failed"` (no invention), `reload` picks up disk changes, unknown action falls back to `answer`.
* Registration: idempotency, singleton, Executive registry mirroring.
* REST endpoints: all seven company_brain endpoints exercised.

Run:

```bash
cd /app/backend && python -m pytest tests/test_company_brain.py -v
```

35 tests, all passing.

---

## 9. Non-goals & guardrails

* **Knowledge editing is out of scope.** The loader is read-only; the reload endpoint re-reads from disk but never writes.
* **No mocks in production code.** Tests use a `RecordingProvider` — a real implementation of the provider contract used solely to observe the AI Runtime path deterministically. Nothing under `backend/company_brain/*` imports test helpers.
* **No modifications to existing layers.** AI Runtime, Executive Intelligence and the Brain Framework were not changed — only extended through their public registration surface.
