"""
CompanyBrain — comprehensive test suite (Production Layer).

Covers every module:
  · Knowledge Loader (spec + supporting docs, missing files, path escape)
  · Knowledge Index (heading parsing, keyword search, doc filter)
  · Context Builder (question / topic / focus_documents / fallback)
  · Prompt Builder (system rules, action directives, source citations)
  · CompanyBrain
      - metadata & spec (P0, correct capabilities)
      - lifecycle (on_load, reload)
      - search action (no LLM call)
      - answer action success path (real AI Runtime, provider substituted)
      - answer action provider-error path (surface error, no invention)
  · Registration helpers (idempotent register, default_brain singleton)
  · Executive registry mirroring (company_brain visible to Executive)
  · REST endpoints (status, knowledge, sources, sections, search, ask, reload)
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Iterator, List

import pytest
from fastapi.testclient import TestClient

from executive import (
    BrainRequest,
    default_brain_registry as executive_default_registry,
)

from brain_framework import get_manager, reset_manager

from ai_runtime import (
    ChatRequest, ChatResponse, MessageRole, TokenUsage,
    reset_runtime,
)
from ai_runtime import runtime as _ai_runtime_module

from company_brain import (
    COMPANY_BRAIN_ID,
    CompanyBrain,
    CompanyContextBuilder,
    CompanyKnowledgeIndex,
    CompanyKnowledgeLoader,
    CompanyPromptBuilder,
    default_brain,
    register_company_brain,
    reset_default_brain,
)
from company_brain.prompts import SYSTEM_PROMPT_AR


# ── shared fixtures ────────────────────────────────────────────────────────
@pytest.fixture()
def temp_project(tmp_path: Path) -> Path:
    """Build a tiny stand-in project root with a minimal spec + docs."""
    (tmp_path / "knowledge" / "brains").mkdir(parents=True)
    (tmp_path / "knowledge" / "company").mkdir(parents=True)

    (tmp_path / "knowledge" / "brains" / "company-brain.md").write_text(
        "company-brain.md\n\n"
        "Company Brain\n\n"
        "---\n\n"
        "3. مصادر المعرفة\n\n"
        "يعتمد على:\n"
        "- company-profile.md\n"
        "- brand-voice.md\n"
        "- pricing-policy.md\n\n"
        "---\n\n"
        "4. القيم\n\n"
        "الجودة والموثوقية أولويتان دائمتان.\n",
        encoding="utf-8",
    )
    (tmp_path / "knowledge" / "company" / "company-profile.md").write_text(
        "# ملف الشركة\n\n"
        "## 1. الاسم\n\nمكتب تجريبي.\n\n"
        "## 2. الرؤية\n\nأن نصبح المرجع الأول.\n"
        "## 3. الرسالة\n\nخدمة تسويقية متكاملة.\n",
        encoding="utf-8",
    )
    (tmp_path / "knowledge" / "company" / "brand-voice.md").write_text(
        "# صوت العلامة\n\n## نبرة\n\nودّية واحترافية.\n",
        encoding="utf-8",
    )
    (tmp_path / "knowledge" / "company" / "pricing-policy.md").write_text(
        "# التسعير\n\n## قواعد\n\nلا خصم يزيد عن ٢٠٪.\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture()
def loader(temp_project: Path) -> CompanyKnowledgeLoader:
    return CompanyKnowledgeLoader(project_root=temp_project)


@pytest.fixture()
def index(loader: CompanyKnowledgeLoader) -> CompanyKnowledgeIndex:
    return CompanyKnowledgeIndex(loader.load())


@pytest.fixture(autouse=True)
def _reset_singletons() -> Iterator[None]:
    """Every test starts with a fresh manager + company brain singletons."""
    reset_default_brain()
    reset_manager()
    reset_runtime()
    yield
    reset_default_brain()
    reset_manager()
    reset_runtime()


# ── Loader ────────────────────────────────────────────────────────────────
class TestKnowledgeLoader:
    def test_loads_spec_and_all_supporting_docs(self, loader: CompanyKnowledgeLoader) -> None:
        bundle = loader.load()
        assert bundle.spec.key == "company-brain"
        assert bundle.spec.role == "spec"
        keys = [d.key for d in bundle.documents]
        assert "company-profile" in keys
        assert "brand-voice" in keys
        assert "pricing-policy" in keys

    def test_missing_supporting_file_recorded(self, temp_project: Path) -> None:
        loader = CompanyKnowledgeLoader(
            project_root=temp_project,
            supporting_files=["company-profile.md", "does-not-exist.md"],
        )
        bundle = loader.load()
        assert "does-not-exist.md" in bundle.missing
        assert any(d.key == "company-profile" for d in bundle.documents)

    def test_spec_missing_raises(self, tmp_path: Path) -> None:
        loader = CompanyKnowledgeLoader(project_root=tmp_path)
        with pytest.raises(Exception):
            loader.load()

    def test_path_escape_rejected(self, temp_project: Path) -> None:
        loader = CompanyKnowledgeLoader(
            project_root=temp_project,
            supporting_files=["../brains/company-brain.md"],
        )
        bundle = loader.load()
        # Path escape rejected → recorded as missing, not loaded.
        assert "../brains/company-brain.md" in bundle.missing

    def test_merges_declared_and_default_sources_without_duplicates(
        self, temp_project: Path,
    ) -> None:
        loader = CompanyKnowledgeLoader(project_root=temp_project)
        bundle = loader.load()
        keys = [d.key for d in bundle.documents]
        # No duplicates even though brand-voice appears in both defaults and declared.
        assert len(keys) == len(set(keys))


# ── Index ─────────────────────────────────────────────────────────────────
class TestKnowledgeIndex:
    def test_indexes_all_documents(self, index: CompanyKnowledgeIndex) -> None:
        docs = index.documents()
        assert "company-brain" in docs
        assert "company-profile" in docs
        assert "brand-voice" in docs
        assert "pricing-policy" in docs
        assert index.size() > 0

    def test_search_returns_ranked_hits(self, index: CompanyKnowledgeIndex) -> None:
        hits = index.search("الرؤية", limit=5)
        assert hits, "expected at least one hit for الرؤية"
        top_section, top_score = hits[0]
        assert top_score > 0.0
        # The vision section belongs to company-profile.
        assert top_section.document_key in {"company-profile", "company-brain"}

    def test_search_empty_query_returns_empty(self, index: CompanyKnowledgeIndex) -> None:
        assert index.search("") == []
        assert index.search("   ") == []

    def test_search_can_filter_by_document(self, index: CompanyKnowledgeIndex) -> None:
        hits = index.search("خصم", limit=5, document_keys=["pricing-policy"])
        assert all(s.document_key == "pricing-policy" for s, _ in hits)

    def test_sections_of_returns_document_scoped_slice(
        self, index: CompanyKnowledgeIndex,
    ) -> None:
        for key in index.documents():
            for s in index.sections_of(key):
                assert s.document_key == key


# ── Context Builder ───────────────────────────────────────────────────────
class TestContextBuilder:
    def test_builds_from_question(self, index: CompanyKnowledgeIndex) -> None:
        builder = CompanyContextBuilder(index)
        ctx = builder.build(
            request_id="r1", action="answer",
            inputs={"question": "ما هي رؤية الشركة؟"},
        )
        assert ctx.question == "ما هي رؤية الشركة؟"
        assert ctx.action == "answer"
        assert ctx.sections, "expected relevant sections to be found"

    def test_action_topics_hydrate_fallback(self, index: CompanyKnowledgeIndex) -> None:
        builder = CompanyContextBuilder(index)
        # No question, no topics → uses _ACTION_TOPICS['identity']
        ctx = builder.build(request_id="r2", action="identity", inputs={})
        assert ctx.sections, "identity action should hydrate from topic seeds"

    def test_focus_documents_scopes_index(self, index: CompanyKnowledgeIndex) -> None:
        builder = CompanyContextBuilder(index)
        ctx = builder.build(
            request_id="r3", action="answer",
            inputs={"question": "قواعد", "focus_documents": ["pricing-policy"]},
        )
        assert ctx.sections
        assert all(s.document_key == "pricing-policy" for s in ctx.sections)

    def test_fallback_when_nothing_matches(self, index: CompanyKnowledgeIndex) -> None:
        builder = CompanyContextBuilder(index)
        ctx = builder.build(
            request_id="r4", action="analyze",
            inputs={"question": "zzzzzz_no_such_topic_qqq"},
        )
        # Falls back to company-brain sections so we always have grounding.
        assert ctx.sections


# ── Prompt Builder ────────────────────────────────────────────────────────
class TestPromptBuilder:
    def test_system_prompt_encodes_working_rules(self) -> None:
        builder = CompanyPromptBuilder()
        # System prompt must forbid inventing information.
        assert "لا تخترع" in builder.system_prompt
        assert builder.system_prompt == SYSTEM_PROMPT_AR

    def test_build_produces_two_messages_with_citations(
        self, index: CompanyKnowledgeIndex,
    ) -> None:
        ctx_builder = CompanyContextBuilder(index)
        ctx = ctx_builder.build(
            request_id="r1", action="answer",
            inputs={"question": "ما هي الرؤية؟"},
        )
        prompt = CompanyPromptBuilder().build(ctx)
        assert len(prompt.messages) == 2
        assert prompt.messages[0].role == MessageRole.SYSTEM
        assert prompt.messages[1].role == MessageRole.USER
        # User prompt must include at least one source key in brackets.
        assert "[company-brain]" in prompt.user or "[company-profile]" in prompt.user
        assert "المعرفة المتاحة" in prompt.user

    def test_empty_context_still_produces_safe_prompt(
        self, index: CompanyKnowledgeIndex,
    ) -> None:
        # Force an empty context.
        from company_brain.context import CompanyContext
        ctx = CompanyContext(request_id="r0", action="answer", question="hi")
        prompt = CompanyPromptBuilder().build(ctx)
        assert "لا توجد معرفة مطابقة" in prompt.user


# ── AI Runtime substitute (real object, provider swapped) ─────────────────
class RecordingProvider:
    """A real BaseAIProvider-compatible object that records requests and
    returns a canned response — NOT a mock library, just a substitutable
    implementation of the provider contract."""

    def __init__(self, *, provider_id: str = "openai", content: str = "OK",
                 error: str | None = None) -> None:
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
            provider_id=self.provider_id,
            configured=self._configured,
            status="healthy",
        )

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.calls.append(request)
        if self._error is not None:
            return ChatResponse(
                request_id=request.request_id,
                provider=self.provider_id, model=request.model or self._default_model,
                error=self._error, usage=TokenUsage(),
            )
        return ChatResponse(
            request_id=request.request_id,
            provider=self.provider_id, model=request.model or self._default_model,
            content=self._content, latency_ms=1.2,
            usage=TokenUsage(input_tokens=10, output_tokens=20, total_tokens=30),
            cost_usd=0.0,
        )

    def stream(self, request):
        return iter(())


def _swap_provider(runtime, provider: RecordingProvider) -> None:
    """Replace every provider in the runtime with the given one."""
    runtime._providers = {provider.provider_id: provider}
    # Rebuild the router so it sees the new provider mapping.
    from ai_runtime.router import AIRouter
    runtime._router = AIRouter(providers=runtime._providers,
                               cost_optimizer=runtime._cost)


# ── CompanyBrain ──────────────────────────────────────────────────────────
class TestCompanyBrain:
    def _make(self, temp_project: Path, provider: RecordingProvider) -> CompanyBrain:
        from ai_runtime import AIRuntime
        runtime = AIRuntime()
        _swap_provider(runtime, provider)
        loader = CompanyKnowledgeLoader(project_root=temp_project)
        brain = CompanyBrain(loader=loader, runtime=runtime)
        brain.on_load()
        return brain

    def test_metadata_declares_p0_and_core_capabilities(self, temp_project: Path) -> None:
        brain = CompanyBrain(loader=CompanyKnowledgeLoader(project_root=temp_project))
        assert brain.id == COMPANY_BRAIN_ID
        assert brain.spec.priority.value == "p0"
        cap_ids = [c.id for c in brain.metadata.capabilities]
        assert "company_identity" in cap_ids
        assert "brand_voice" in cap_ids
        assert "pricing_policy" in cap_ids
        assert "alignment_verification" in cap_ids

    def test_search_action_never_calls_llm(self, temp_project: Path) -> None:
        provider = RecordingProvider(content="should not be called")
        brain = self._make(temp_project, provider)
        request = BrainRequest(
            request_id="rq1", action="search",
            inputs={"question": "الرؤية"},
        )
        response = brain.execute(request)
        assert response.status == "completed"
        assert response.output["action"] == "search"
        assert response.output["matches"], "search must return matches"
        assert provider.calls == [], "search action must not call AI Runtime"
        assert response.metadata.get("sources")

    def test_answer_action_calls_runtime_with_grounded_prompt(
        self, temp_project: Path,
    ) -> None:
        provider = RecordingProvider(content="الرؤية: أن نصبح المرجع الأول. [company-profile]")
        brain = self._make(temp_project, provider)
        request = BrainRequest(
            request_id="rq2", action="answer",
            inputs={"question": "ما هي الرؤية؟"},
        )
        response = brain.execute(request)
        assert response.status == "completed"
        assert response.output["answer"].startswith("الرؤية")
        assert provider.calls, "answer action must call AI Runtime"
        chat = provider.calls[0]
        # System prompt must carry the working rules.
        assert chat.messages[0].role == MessageRole.SYSTEM
        assert "لا تخترع" in chat.messages[0].content
        # Grounding sections must appear in the user message.
        assert "[company-profile]" in chat.messages[1].content
        # Sources returned in metadata.
        keys = [s["document_key"] for s in response.metadata["sources"]]
        assert "company-profile" in keys or "company-brain" in keys

    def test_answer_action_surfaces_provider_error(self, temp_project: Path) -> None:
        provider = RecordingProvider(error="quota exceeded")
        brain = self._make(temp_project, provider)
        request = BrainRequest(
            request_id="rq3", action="answer",
            inputs={"question": "أي شيء"},
        )
        response = brain.execute(request)
        assert response.status == "failed"
        assert response.output["answer"] == ""
        assert "quota exceeded" in " ".join(response.errors)

    def test_reload_re_reads_disk(self, temp_project: Path) -> None:
        brain = CompanyBrain(loader=CompanyKnowledgeLoader(project_root=temp_project))
        brain.on_load()
        first_sections = brain.index.size()
        # Add another supporting doc on disk and reload.
        (temp_project / "knowledge" / "company" / "quality-policy.md").write_text(
            "# سياسة الجودة\n\n## المعيار\n\nصفر تسامح مع الأخطاء المؤسسية.\n",
            encoding="utf-8",
        )
        summary = brain.reload()
        assert summary["sections_indexed"] >= first_sections
        assert any(d["key"] == "quality-policy" for d in summary["documents"])

    def test_unknown_action_falls_back_to_answer(self, temp_project: Path) -> None:
        provider = RecordingProvider(content="ok")
        brain = self._make(temp_project, provider)
        response = brain.execute(BrainRequest(
            request_id="rq4", action="whatever_new_action",
            inputs={"question": "hi"},
        ))
        assert response.status == "completed"
        assert response.output["action"] == "answer"


# ── Registration ──────────────────────────────────────────────────────────
class TestRegistration:
    def test_register_installs_brain_into_framework(self, temp_project: Path) -> None:
        # Use a manager with the given project root.
        from brain_framework.manager import BrainManager
        manager = BrainManager(project_root=str(temp_project))
        brain = register_company_brain(manager)
        assert manager.registry.has(COMPANY_BRAIN_ID)
        assert brain.id == COMPANY_BRAIN_ID

    def test_register_is_idempotent(self) -> None:
        first = register_company_brain()
        second = register_company_brain()
        assert first is second

    def test_default_brain_singleton(self) -> None:
        b1 = default_brain()
        b2 = default_brain()
        assert b1 is b2

    def test_executive_registry_mirrors_company_brain(self) -> None:
        register_company_brain()
        executive_ids = [m.id for m in executive_default_registry().list_metadata()]
        assert COMPANY_BRAIN_ID in executive_ids


# ── REST endpoints ────────────────────────────────────────────────────────
@pytest.fixture()
def client() -> Iterator[TestClient]:
    # Import here so the fresh singletons kick in.
    from server import app  # noqa: WPS433
    with TestClient(app) as c:
        yield c


class TestCompanyBrainAPI:
    def test_status_endpoint(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/status")
        assert response.status_code == 200
        body = response.json()
        assert body["brain_id"] == COMPANY_BRAIN_ID
        assert body["state"] in {"ready", "loading", "registered"}
        assert body["priority"] == "p0"

    def test_knowledge_endpoint_lists_loaded_docs(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/knowledge")
        assert response.status_code == 200
        body = response.json()
        assert body["spec"]["key"] == "company-brain"
        assert isinstance(body["documents"], list)
        assert body["sections_indexed"] > 0

    def test_sources_endpoint(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/knowledge/sources")
        assert response.status_code == 200
        body = response.json()
        assert body["spec"]["filename"] == "company-brain.md"

    def test_sections_endpoint_with_filter(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/knowledge/sections",
                              params={"document_key": "company-brain", "limit": 5})
        assert response.status_code == 200
        body = response.json()
        for s in body["sections"]:
            assert s["document_key"] == "company-brain"

    def test_search_endpoint_returns_matches(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/search",
                              params={"q": "الرؤية", "limit": 3})
        assert response.status_code == 200
        body = response.json()
        assert body["query"] == "الرؤية"
        assert isinstance(body["matches"], list)

    def test_search_endpoint_requires_query(self, client: TestClient) -> None:
        response = client.get("/api/company_brain/search", params={"q": ""})
        assert response.status_code == 400

    def test_ask_endpoint_search_action(self, client: TestClient) -> None:
        # Search action never invokes LLM — always available.
        payload = {"action": "search", "inputs": {"question": "الرؤية"}}
        response = client.post("/api/company_brain/ask", json=payload)
        assert response.status_code == 200
        body = response.json()
        assert body["brain_id"] == COMPANY_BRAIN_ID
        assert body["output"]["action"] == "search"

    def test_reload_endpoint(self, client: TestClient) -> None:
        response = client.post("/api/company_brain/reload")
        assert response.status_code == 200
        body = response.json()
        assert body["sections_indexed"] > 0
