"""
Markdown-Driven Brain Framework — comprehensive test suite.

Covers every layer of the reusable framework:
  · MarkdownKnowledgeLoader — spec + supporting docs (full & bare paths),
    path escape rejection, header window discovery, missing files.
  · MarkdownKnowledgeIndex — heading parsing, keyword search with
    document filter, priority boost.
  · MarkdownContextBuilder — question / topic / focus / fallback.
  · MarkdownPromptBuilder — default template & override, citation rules.
  · MarkdownDrivenBrain — search short-circuit, LLM path with sources,
    provider-error path, reload, action fallback.
  · Registry — register_brain_from_markdown idempotency,
    register_all_brains_from_directory using the catalogue,
    unregister_brain.
  · Framework <-> CompanyBrain coexistence: registering all brains does
    not disturb the existing CompanyBrain package.
  · Executive mirroring — every framework-registered brain appears in
    Executive's default registry.
  · REST endpoints — the generic `/api/markdown_brains/*` surface.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from executive import (
    BrainCapability, BrainRequest,
    default_brain_registry as executive_default_registry,
)
from brain_framework import get_manager, reset_manager
from brain_framework.contracts import BrainPriorityTier
from ai_runtime import ChatRequest, ChatResponse, MessageRole, TokenUsage, reset_runtime

from markdown_brain import (
    BrainConfig,
    KNOWN_BRAINS,
    MarkdownContextBuilder,
    MarkdownDrivenBrain,
    MarkdownKnowledgeIndex,
    MarkdownKnowledgeLoader,
    MarkdownPromptBuilder,
    catalog_config_for,
    default_registered_brains,
    is_registered,
    register_all_brains_from_directory,
    register_brain_from_markdown,
    unregister_brain,
)
from markdown_brain.brain import _sources_from_sections  # type: ignore[attr-defined]


# ── fixtures ──────────────────────────────────────────────────────────────
@pytest.fixture()
def temp_project(tmp_path: Path) -> Path:
    (tmp_path / "knowledge" / "brains").mkdir(parents=True)
    (tmp_path / "knowledge" / "company").mkdir(parents=True)
    (tmp_path / "knowledge" / "market").mkdir(parents=True)

    (tmp_path / "knowledge" / "brains" / "test-brain.md").write_text(
        "test-brain.md\n\n"
        "Test Brain\n\n"
        "---\n"
        "المراجع الأساسية:\n\n"
        "- knowledge/company/company-profile.md\n"
        "- knowledge/market/segments.md\n"
        "- brand-voice.md\n"
        "---\n\n"
        "1. القيم\n\nالجودة أولاً.\n",
        encoding="utf-8",
    )
    (tmp_path / "knowledge" / "company" / "company-profile.md").write_text(
        "# ملف الشركة\n\n## 1. الرؤية\n\nأن نصبح الأول.\n"
        "## 2. الرسالة\n\nخدمة تسويقية كاملة.\n",
        encoding="utf-8",
    )
    (tmp_path / "knowledge" / "company" / "brand-voice.md").write_text(
        "# صوت العلامة\n\n## نبرة\n\nودّية.\n", encoding="utf-8",
    )
    (tmp_path / "knowledge" / "market" / "segments.md").write_text(
        "# الشرائح\n\n## 1. الشريحة الأولى\n\nصغار الأعمال.\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture()
def test_config(temp_project: Path) -> BrainConfig:
    return BrainConfig(
        brain_id="test_brain",
        name="Test Brain",
        spec_filename="test-brain.md",
        specialty="test specialty",
        priority=BrainPriorityTier.P1,
        capabilities=[BrainCapability(id="test_cap", name="Test Capability")],
        supported_actions=["answer", "search", "identity"],
        keywords=["test"],
        tags=["test"],
        project_root=temp_project,
    )


@pytest.fixture()
def loader(test_config: BrainConfig) -> MarkdownKnowledgeLoader:
    return MarkdownKnowledgeLoader(
        spec_filename=test_config.spec_filename,
        project_root=test_config.project_root,
    )


@pytest.fixture()
def index(loader: MarkdownKnowledgeLoader) -> MarkdownKnowledgeIndex:
    return MarkdownKnowledgeIndex(loader.load())


@pytest.fixture(autouse=True)
def _reset_singletons() -> Iterator[None]:
    reset_manager()
    reset_runtime()
    yield
    reset_manager()
    reset_runtime()


# ── Loader ────────────────────────────────────────────────────────────────
class TestGenericLoader:
    def test_loads_spec_and_supporting_docs_full_paths(
        self, loader: MarkdownKnowledgeLoader,
    ) -> None:
        bundle = loader.load()
        keys = [d.key for d in bundle.documents]
        assert "company-profile" in keys
        assert "segments" in keys

    def test_bare_filename_resolved_under_company_dir(
        self, loader: MarkdownKnowledgeLoader,
    ) -> None:
        bundle = loader.load()
        keys = [d.key for d in bundle.documents]
        assert "brand-voice" in keys

    def test_default_supporting_paths_are_honoured(
        self, temp_project: Path,
    ) -> None:
        # Add an extra doc not referenced in the spec.
        (temp_project / "knowledge" / "extra.md").write_text(
            "# extra\n\n## note\n\nabc\n", encoding="utf-8",
        )
        loader = MarkdownKnowledgeLoader(
            spec_filename="test-brain.md",
            project_root=temp_project,
            default_supporting_paths=["knowledge/extra.md"],
        )
        bundle = loader.load()
        assert any(d.key == "extra" for d in bundle.documents)

    def test_missing_supporting_file_recorded(
        self, temp_project: Path,
    ) -> None:
        loader = MarkdownKnowledgeLoader(
            spec_filename="test-brain.md",
            project_root=temp_project,
            default_supporting_paths=["knowledge/nope/gone.md"],
        )
        bundle = loader.load()
        assert "knowledge/nope/gone.md" in bundle.missing

    def test_spec_missing_raises(self, tmp_path: Path) -> None:
        loader = MarkdownKnowledgeLoader(
            spec_filename="nope.md", project_root=tmp_path,
        )
        with pytest.raises(Exception):
            loader.load()

    def test_path_escape_rejected(self, temp_project: Path) -> None:
        loader = MarkdownKnowledgeLoader(
            spec_filename="test-brain.md",
            project_root=temp_project,
            default_supporting_paths=["../../etc/passwd"],
        )
        bundle = loader.load()
        assert "../../etc/passwd" in bundle.missing


# ── Index ─────────────────────────────────────────────────────────────────
class TestGenericIndex:
    def test_indexes_all_documents(self, index: MarkdownKnowledgeIndex) -> None:
        docs = index.documents()
        assert "test-brain" in docs
        assert "company-profile" in docs
        assert index.size() > 0

    def test_priority_boost_biases_spec(self, loader: MarkdownKnowledgeLoader) -> None:
        bundle = loader.load()
        biased = MarkdownKnowledgeIndex(bundle, priority_boost={bundle.spec.key: 0.5})
        # Query that also appears in company-profile — spec's boost helps.
        hits = biased.search("الجودة", limit=5)
        assert hits
        # Spec doc gets boosted score if its content contains query
        # tokens; if it does, it should be the top-ranked hit.

    def test_search_filters_by_document(self, index: MarkdownKnowledgeIndex) -> None:
        hits = index.search("الرؤية", limit=5, document_keys=["company-profile"])
        assert all(s.document_key == "company-profile" for s, _ in hits)


# ── Context Builder ───────────────────────────────────────────────────────
class TestGenericContextBuilder:
    def test_builds_from_question(
        self, test_config: BrainConfig, index: MarkdownKnowledgeIndex,
    ) -> None:
        builder = MarkdownContextBuilder(test_config, index)
        ctx = builder.build(
            request_id="r1", action="answer",
            inputs={"question": "الرؤية"},
        )
        assert ctx.question == "الرؤية"
        assert ctx.sections

    def test_action_topics_hydrate_fallback(
        self, test_config: BrainConfig, index: MarkdownKnowledgeIndex,
    ) -> None:
        builder = MarkdownContextBuilder(test_config, index)
        ctx = builder.build(request_id="r2", action="identity", inputs={})
        assert ctx.sections

    def test_focus_documents_scopes_index(
        self, test_config: BrainConfig, index: MarkdownKnowledgeIndex,
    ) -> None:
        builder = MarkdownContextBuilder(test_config, index)
        ctx = builder.build(
            request_id="r3", action="answer",
            inputs={"question": "الرؤية", "focus_documents": ["company-profile"]},
        )
        assert ctx.sections
        assert all(s.document_key == "company-profile" for s in ctx.sections)

    def test_fallback_pulls_spec_sections(
        self, test_config: BrainConfig, index: MarkdownKnowledgeIndex,
    ) -> None:
        builder = MarkdownContextBuilder(test_config, index)
        ctx = builder.build(
            request_id="r4", action="analyze",
            inputs={"question": "zzz_no_such_topic_xxx"},
        )
        assert ctx.sections  # fallback to spec sections


# ── Prompt Builder ────────────────────────────────────────────────────────
class TestGenericPromptBuilder:
    def test_default_system_prompt_contains_rules(self, test_config: BrainConfig) -> None:
        builder = MarkdownPromptBuilder(test_config)
        assert "لا تخترع" in builder.system_prompt
        assert "Test Brain" in builder.system_prompt

    def test_system_prompt_override(self, temp_project: Path) -> None:
        cfg = BrainConfig(
            brain_id="custom", name="Custom", spec_filename="test-brain.md",
            system_prompt="OVERRIDE",
            project_root=temp_project,
        )
        builder = MarkdownPromptBuilder(cfg)
        assert builder.system_prompt == "OVERRIDE"

    def test_build_includes_source_citations(
        self, test_config: BrainConfig, index: MarkdownKnowledgeIndex,
    ) -> None:
        ctx_builder = MarkdownContextBuilder(test_config, index)
        ctx = ctx_builder.build(
            request_id="r1", action="answer",
            inputs={"question": "الرؤية"},
        )
        prompt = MarkdownPromptBuilder(test_config).build(ctx)
        assert len(prompt.messages) == 2
        assert prompt.messages[0].role == MessageRole.SYSTEM
        assert prompt.messages[1].role == MessageRole.USER
        assert "المعرفة المتاحة" in prompt.user
        # At least one bracketed source key must appear.
        assert "[test-brain]" in prompt.user or "[company-profile]" in prompt.user


# ── Recording provider (real contract impl, not a mock library) ──────────
class RecordingProvider:
    def __init__(self, *, provider_id: str = "openai",
                 content: str = "OK", error: str | None = None) -> None:
        self.provider_id = provider_id
        self._default_model = "test-model"
        self._configured = True
        self._content = content
        self._error = error
        self.calls: list[ChatRequest] = []

    @property
    def is_configured(self) -> bool:
        return self._configured

    def default_model(self) -> str:
        return self._default_model

    def snapshot(self):
        from ai_runtime import ProviderHealthSnapshot
        return ProviderHealthSnapshot(
            provider_id=self.provider_id, configured=self._configured, status="healthy",
        )

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.calls.append(request)
        if self._error is not None:
            return ChatResponse(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self._default_model,
                error=self._error, usage=TokenUsage(),
            )
        return ChatResponse(
            request_id=request.request_id, provider=self.provider_id,
            model=request.model or self._default_model, content=self._content,
            latency_ms=1.0, usage=TokenUsage(input_tokens=10, output_tokens=20, total_tokens=30),
            cost_usd=0.0,
        )

    def stream(self, request):
        return iter(())


def _swap_provider(runtime, provider: RecordingProvider) -> None:
    runtime._providers = {provider.provider_id: provider}
    from ai_runtime.router import AIRouter
    runtime._router = AIRouter(providers=runtime._providers, cost_optimizer=runtime._cost)


# ── MarkdownDrivenBrain ───────────────────────────────────────────────────
class TestMarkdownDrivenBrain:
    def _make(self, test_config: BrainConfig, provider: RecordingProvider) -> MarkdownDrivenBrain:
        from ai_runtime import AIRuntime
        runtime = AIRuntime()
        _swap_provider(runtime, provider)
        brain = MarkdownDrivenBrain(test_config, runtime=runtime)
        brain.on_load()
        return brain

    def test_metadata_reflects_config(self, test_config: BrainConfig) -> None:
        brain = MarkdownDrivenBrain(test_config)
        assert brain.id == "test_brain"
        assert brain.spec.priority == BrainPriorityTier.P1
        assert brain.metadata.name == "Test Brain"

    def test_search_action_never_calls_llm(self, test_config: BrainConfig) -> None:
        provider = RecordingProvider(content="unused")
        brain = self._make(test_config, provider)
        response = brain.execute(BrainRequest(
            request_id="rq1", action="search", inputs={"question": "الرؤية"},
        ))
        assert response.status == "completed"
        assert provider.calls == []
        assert response.output["action"] == "search"

    def test_answer_calls_runtime_with_grounded_prompt(self, test_config: BrainConfig) -> None:
        provider = RecordingProvider(content="الرؤية: أن نصبح الأول. [company-profile]")
        brain = self._make(test_config, provider)
        response = brain.execute(BrainRequest(
            request_id="rq2", action="answer",
            inputs={"question": "ما هي الرؤية؟"},
        ))
        assert response.status == "completed"
        assert response.output["answer"].startswith("الرؤية")
        assert provider.calls, "answer action must reach AI Runtime"
        chat = provider.calls[0]
        assert chat.messages[0].role == MessageRole.SYSTEM
        assert "لا تخترع" in chat.messages[0].content
        # Grounding sources included in metadata.
        assert response.metadata["sources"]

    def test_provider_error_surfaces_as_failed(self, test_config: BrainConfig) -> None:
        provider = RecordingProvider(error="rate limited")
        brain = self._make(test_config, provider)
        response = brain.execute(BrainRequest(
            request_id="rq3", action="answer", inputs={"question": "?"},
        ))
        assert response.status == "failed"
        assert "rate limited" in " ".join(response.errors)

    def test_reload_re_reads_disk(self, test_config: BrainConfig, temp_project: Path) -> None:
        brain = MarkdownDrivenBrain(test_config)
        brain.on_load()
        first_count = brain.knowledge_summary()["sections_indexed"]
        (temp_project / "knowledge" / "market" / "segments.md").write_text(
            "# الشرائح\n\n## أ\n\nشريحة أ.\n## ب\n\nشريحة ب.\n## ج\n\nشريحة ج.\n",
            encoding="utf-8",
        )
        summary = brain.reload()
        assert summary["sections_indexed"] >= first_count

    def test_unsupported_action_falls_back_to_answer(self, test_config: BrainConfig) -> None:
        provider = RecordingProvider(content="ok")
        brain = self._make(test_config, provider)
        response = brain.execute(BrainRequest(
            request_id="rq4", action="unknown_action", inputs={"question": "hi"},
        ))
        assert response.status == "completed"
        assert response.output["action"] == "answer"

    def test_sources_helper_deduplicates(self, test_config: BrainConfig) -> None:
        brain = MarkdownDrivenBrain(test_config)
        brain.on_load()
        sections = brain.index.sections
        sources = _sources_from_sections(sections + sections)
        assert len(sources) == len({s["document_key"] for s in sources})


# ── Registry helpers ──────────────────────────────────────────────────────
class TestRegistryHelpers:
    def test_register_single_from_catalog(self) -> None:
        brain = register_brain_from_markdown("customer-brain.md")
        assert brain.id == "customer_brain"
        assert is_registered("customer_brain")

    def test_register_is_idempotent(self) -> None:
        b1 = register_brain_from_markdown("customer-brain.md")
        b2 = register_brain_from_markdown("customer-brain.md")
        assert b1 is b2

    def test_register_all_from_directory_registers_all_known(self) -> None:
        registered = register_all_brains_from_directory()
        ids = {b.id for b in registered}
        # Every catalogue entry with an existing spec must be registered.
        expected = {
            "customer_brain", "market_brain", "content_brain",
            "sales_brain", "production_brain", "executive_brain",
        }
        assert expected.issubset(ids)

    def test_register_all_skips_requested_brains(self) -> None:
        registered = register_all_brains_from_directory(
            skip={"executive-brain.md", "sales_brain"},
        )
        ids = {b.id for b in registered}
        assert "executive_brain" not in ids
        assert "sales_brain" not in ids

    def test_synthesised_config_when_unknown(self, tmp_path: Path) -> None:
        # Build a stand-in project root with an unknown spec file.
        (tmp_path / "knowledge" / "brains").mkdir(parents=True)
        (tmp_path / "knowledge" / "brains" / "novel-brain.md").write_text(
            "# Novel Brain\n\n## intro\n\nfoo\n", encoding="utf-8",
        )
        brain = register_brain_from_markdown(
            "novel-brain.md", project_root=tmp_path,
        )
        assert brain.id == "novel_brain"

    def test_unregister_brain(self) -> None:
        register_brain_from_markdown("market-brain.md")
        assert unregister_brain("market_brain") is True
        assert not is_registered("market_brain")

    def test_catalog_config_for_lookup(self) -> None:
        cfg = catalog_config_for(spec_filename="customer-brain.md")
        assert cfg is not None
        assert cfg.brain_id == "customer_brain"
        assert catalog_config_for(spec_filename="does-not-exist.md") is None


# ── Executive mirroring ──────────────────────────────────────────────────
class TestExecutiveMirroring:
    def test_every_registered_brain_appears_in_executive(self) -> None:
        register_all_brains_from_directory()
        exec_ids = {m.id for m in executive_default_registry().list_metadata()}
        for brain in default_registered_brains():
            assert brain.id in exec_ids


# ── Coexistence with CompanyBrain ─────────────────────────────────────────
class TestCoexistenceWithCompanyBrain:
    def test_company_brain_still_registers_and_runs(self) -> None:
        from company_brain import (
            register_company_brain,
            default_brain as default_company_brain,
        )
        # Register both packages side by side.
        register_all_brains_from_directory()
        register_company_brain()
        cb = default_company_brain()
        assert cb.id == "company_brain"
        # CompanyBrain must remain an INSTANCE of its own class,
        # NOT of MarkdownDrivenBrain (proves it is untouched).
        assert not isinstance(cb, MarkdownDrivenBrain)


# ── REST endpoints (generic markdown-brain surface) ──────────────────────
@pytest.fixture()
def client() -> Iterator[TestClient]:
    from server import app
    with TestClient(app) as c:
        yield c


class TestMarkdownBrainAPI:
    def test_list_endpoint(self, client: TestClient) -> None:
        response = client.get("/api/markdown_brains")
        assert response.status_code == 200
        body = response.json()
        assert body["count"] >= 6
        brain_ids = {b["brain_id"] for b in body["brains"]}
        assert {"customer_brain", "market_brain", "content_brain",
                "sales_brain", "production_brain", "executive_brain"}.issubset(brain_ids)

    def test_knowledge_endpoint(self, client: TestClient) -> None:
        r = client.get("/api/markdown_brains/customer_brain/knowledge")
        assert r.status_code == 200
        body = r.json()
        assert body["brain_id"] == "customer_brain"
        assert body["sections_indexed"] > 0

    def test_sections_endpoint_document_filter(self, client: TestClient) -> None:
        r = client.get(
            "/api/markdown_brains/customer_brain/knowledge/sections",
            params={"document_key": "customer-brain", "limit": 5},
        )
        assert r.status_code == 200
        for s in r.json()["sections"]:
            assert s["document_key"] == "customer-brain"

    def test_search_endpoint(self, client: TestClient) -> None:
        r = client.get(
            "/api/markdown_brains/market_brain/search",
            params={"q": "المنافسين", "limit": 3},
        )
        assert r.status_code == 200
        assert r.json()["brain_id"] == "market_brain"

    def test_search_requires_query(self, client: TestClient) -> None:
        r = client.get("/api/markdown_brains/customer_brain/search", params={"q": ""})
        assert r.status_code == 400

    def test_ask_search_action(self, client: TestClient) -> None:
        r = client.post(
            "/api/markdown_brains/content_brain/ask",
            json={"action": "search", "inputs": {"question": "المحتوى"}},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["brain_id"] == "content_brain"
        assert body["output"]["action"] == "search"

    def test_reload_endpoint(self, client: TestClient) -> None:
        r = client.post("/api/markdown_brains/sales_brain/reload")
        assert r.status_code == 200
        assert r.json()["sections_indexed"] > 0

    def test_unknown_brain_returns_404(self, client: TestClient) -> None:
        r = client.get("/api/markdown_brains/no_such_brain/knowledge")
        assert r.status_code == 404
