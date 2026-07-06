"""
Capability Runtime — unit-level tests for Epic 2.

Covers:
  · Base contracts (metadata / status / health check)
  · Registry: register / query / by-kind / by-supported-task / selection
  · Factory: dependency injection + blueprints + build_all + build_into
  · Mock capabilities of every kind (LLM/Image/Vision/PDF/Audio/Embedding/Tool)
  · Failure handling (disabled / unavailable / exception in _run)
  · Multiple capabilities & selection preferring AVAILABLE
  · Full compatibility with Task Engine (Epic 1) — executor uses registry
  · Epic-1 runner path still works when registry is not provided
"""
from __future__ import annotations

from typing import Any, Dict, List

import pytest

from task_engine import (
    BaseCapability,
    CapabilityFactory,
    CapabilityKind,
    CapabilityMetadata,
    CapabilityRegistry,
    CapabilityRequest,
    CapabilityStatus,
    HealthCheckResult,
    TaskEngine,
    TaskRequest,
    TaskStatus,
    build_default_mock_registry,
)
from task_engine.capabilities import (
    AudioCapability,
    EmbeddingCapability,
    ImageCapability,
    LLMCapability,
    MockAudioCapability,
    MockEmbeddingCapability,
    MockImageCapability,
    MockLLMCapability,
    MockPDFCapability,
    MockToolCapability,
    MockVisionCapability,
    PDFCapability,
    ToolCapability,
    VisionCapability,
)


# ── helpers ──────────────────────────────────────────────────────────────────
def _meta(cid: str, kind: CapabilityKind, tasks=None, **overrides: Any) -> CapabilityMetadata:
    base = dict(
        id=cid, version="test-1.0", kind=kind, provider="mock",
        supported_tasks=tasks or [], supported_modes=["sync"],
    )
    base.update(overrides)
    return CapabilityMetadata(**base)


# ── Contracts ────────────────────────────────────────────────────────────────
def test_capability_metadata_defaults():
    meta = _meta("cap.a", CapabilityKind.LLM, tasks=["customer_analysis"])
    assert meta.provider == "mock"
    assert meta.timeout == 30.0
    assert meta.streaming_support is False
    assert meta.supported_modes == ["sync"]


def test_capability_status_enum_completeness():
    values = {s.value for s in CapabilityStatus}
    assert values == {"available", "unavailable", "disabled", "error"}


def test_capability_kind_enum_covers_seven_kinds():
    values = {k.value for k in CapabilityKind}
    assert values == {"llm", "image", "vision", "pdf", "audio", "embedding", "tool"}


# ── BaseCapability wraps exceptions and honours status ──────────────────────
def test_base_capability_returns_error_response_on_exception():
    class ExplodingLLM(LLMCapability):
        def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
            raise RuntimeError("boom")

    cap = ExplodingLLM(_meta("cap.explode", CapabilityKind.LLM))
    response = cap.execute(CapabilityRequest(payload={"prompt": "x"}))
    assert response.status is CapabilityStatus.ERROR
    assert response.error == "boom"
    assert response.output == {}


def test_base_capability_short_circuits_when_disabled():
    cap = MockLLMCapability(_meta("cap.llm", CapabilityKind.LLM))
    cap.disable()
    response = cap.execute(CapabilityRequest(payload={"prompt": "x"}))
    assert response.status is CapabilityStatus.DISABLED
    assert "disabled" in (response.error or "")


def test_base_capability_health_check_reports_available():
    cap = MockLLMCapability(_meta("cap.llm.h", CapabilityKind.LLM))
    result: HealthCheckResult = cap.health_check()
    assert result.status is CapabilityStatus.AVAILABLE
    assert result.capability_id == cap.id


def test_base_capability_metadata_kind_mismatch_rejected():
    with pytest.raises(AssertionError):
        # Trying to build an LLM class with IMAGE metadata must fail.
        MockLLMCapability(_meta("cap.wrong", CapabilityKind.IMAGE))


# ── Mock capabilities of every kind actually work ───────────────────────────
def test_mock_llm_returns_text():
    cap = MockLLMCapability(_meta("cap.llm.text", CapabilityKind.LLM))
    response = cap.execute(CapabilityRequest(payload={"prompt": "hello"}))
    assert "text" in response.output
    assert response.confidence == 82.0


def test_mock_image_returns_asset_url():
    cap = MockImageCapability(_meta("cap.image", CapabilityKind.IMAGE))
    response = cap.execute(CapabilityRequest(payload={"prompt": "brand", "width": 512, "height": 512}))
    assert response.output["asset_url"].startswith("mock://image/")
    assert response.output["width"] == 512


def test_mock_vision_returns_labels_and_caption():
    cap = MockVisionCapability(_meta("cap.vision", CapabilityKind.VISION))
    response = cap.execute(CapabilityRequest(payload={"image_ref": "https://example/x.jpg"}))
    assert response.output["labels"] == ["mock-label-a", "mock-label-b"]
    assert "describes" in response.output["caption"]


def test_mock_pdf_returns_pages_and_snippets():
    cap = MockPDFCapability(_meta("cap.pdf", CapabilityKind.PDF))
    response = cap.execute(CapabilityRequest(payload={"document_ref": "s3://d.pdf", "pages": 5}))
    assert response.output["pages"] == 5
    assert len(response.output["text_snippets"]) == 2


def test_mock_audio_stt_and_tts_paths():
    cap = MockAudioCapability(_meta("cap.audio", CapabilityKind.AUDIO))
    stt = cap.execute(CapabilityRequest(payload={"audio_ref": "clip.wav"}))
    assert "transcript" in stt.output
    tts = cap.execute(CapabilityRequest(payload={"audio_ref": "hello", "mode": "tts"}))
    assert tts.output["asset_url"].endswith(".wav")


def test_mock_embedding_returns_deterministic_vectors():
    cap = MockEmbeddingCapability(_meta("cap.emb", CapabilityKind.EMBEDDING))
    resp1 = cap.execute(CapabilityRequest(payload={"texts": ["a", "b"], "dimensions": 4}))
    resp2 = cap.execute(CapabilityRequest(payload={"texts": ["a", "b"], "dimensions": 4}))
    assert resp1.output["vectors"] == resp2.output["vectors"]
    assert resp1.output["dimensions"] == 4


def test_mock_tool_echoes_arguments():
    cap = MockToolCapability(_meta("cap.tool", CapabilityKind.TOOL))
    response = cap.execute(CapabilityRequest(payload={"tool_name": "sum", "arguments": {"a": 1, "b": 2}}))
    assert response.output["tool"] == "sum"
    assert response.output["arguments"] == {"a": 1, "b": 2}


# ── Registry ─────────────────────────────────────────────────────────────────
def test_registry_register_and_lookup_by_id():
    registry = CapabilityRegistry()
    cap = MockLLMCapability(_meta("cap.a", CapabilityKind.LLM, tasks=["customer_analysis"]))
    registry.register(cap)
    assert registry.has("cap.a")
    assert registry.get("cap.a") is cap
    with pytest.raises(ValueError):
        registry.register(cap)  # duplicate


def test_registry_replace_is_idempotent():
    registry = CapabilityRegistry()
    cap1 = MockLLMCapability(_meta("cap.a", CapabilityKind.LLM))
    cap2 = MockLLMCapability(_meta("cap.a", CapabilityKind.LLM, provider="mock-2"))
    registry.replace(cap1)
    registry.replace(cap2)
    assert registry.get("cap.a") is cap2


def test_registry_by_kind_and_by_supported_task():
    registry = build_default_mock_registry()
    llms = registry.by_kind(CapabilityKind.LLM)
    assert len(llms) == 1
    supporting_customer = registry.by_supported_task("customer_analysis")
    assert any(c.id == "mock.llm" for c in supporting_customer)


def test_registry_resolve_first_prefers_available():
    registry = CapabilityRegistry()
    disabled = MockLLMCapability(_meta("cap.disabled", CapabilityKind.LLM, tasks=["t"]))
    disabled.disable()
    available = MockLLMCapability(_meta("cap.available", CapabilityKind.LLM, tasks=["t"]))
    registry.register(disabled)
    registry.register(available)
    resolved = registry.resolve_first(kind=CapabilityKind.LLM, task_id="t")
    assert resolved is available


def test_registry_health_check_all_and_status_summary():
    registry = build_default_mock_registry()
    results = registry.health_check_all()
    assert len(results) == 7
    assert all(r.status is CapabilityStatus.AVAILABLE for r in results)
    summary = registry.status_summary()
    assert summary.get("available") == 7


def test_registry_require_raises_for_missing():
    registry = CapabilityRegistry()
    with pytest.raises(KeyError):
        registry.require("nope")


# ── Factory + DI ─────────────────────────────────────────────────────────────
def test_factory_dependency_injection_via_class():
    factory = CapabilityFactory()
    factory.provide("api_key_bag", lambda: {"secret": "opaque"})

    class LLMNeedingBag(LLMCapability):
        def __init__(self, metadata: CapabilityMetadata, api_key_bag: Dict[str, Any]) -> None:
            super().__init__(metadata)
            self.api_key_bag = api_key_bag

        def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
            return {"text": f"key={self.api_key_bag['secret']}::{prompt}"}

    key = factory.register_class(
        LLMNeedingBag,
        metadata=_meta("cap.di", CapabilityKind.LLM),
        dependencies=["api_key_bag"],
    )
    cap = factory.build(key)
    response = cap.execute(CapabilityRequest(payload={"prompt": "hi"}))
    assert "opaque" in response.output["text"]


def test_factory_builder_variant_and_build_into_registry():
    factory = CapabilityFactory()

    def build_tool(metadata: CapabilityMetadata, deps: Dict[str, Any]) -> BaseCapability:
        class InlineTool(ToolCapability):
            def invoke(self, tool_name: str, arguments: Dict[str, Any], **options: Any) -> Dict[str, Any]:
                return {"tool": tool_name, "arguments": arguments, "result": "built-inline"}
        return InlineTool(metadata)

    factory.register_builder("inline-tool", build_tool, metadata=_meta("cap.inline", CapabilityKind.TOOL))
    registry = factory.build_into(CapabilityRegistry())
    assert registry.has("cap.inline")


def test_factory_missing_dependency_raises():
    factory = CapabilityFactory()

    class NeedsThing(LLMCapability):
        def __init__(self, metadata: CapabilityMetadata, thing: Any) -> None:
            super().__init__(metadata)

        def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
            return {"text": prompt}

    factory.register_class(NeedsThing, metadata=_meta("c", CapabilityKind.LLM), dependencies=["thing"])
    with pytest.raises(KeyError):
        factory.build("NeedsThing")


def test_factory_kinds_summary():
    factory = CapabilityFactory()
    factory.register_class(MockLLMCapability, metadata=_meta("a", CapabilityKind.LLM))
    factory.register_class(MockImageCapability, metadata=_meta("b", CapabilityKind.IMAGE), alias="img")
    counts = factory.kinds()
    assert counts.get(CapabilityKind.LLM) == 1
    assert counts.get(CapabilityKind.IMAGE) == 1


# ── Task Engine integration: registry-driven execution ──────────────────────
def test_executor_uses_capability_registry_when_no_runner():
    registry = CapabilityRegistry()
    llm = MockLLMCapability(_meta(
        "customer_intelligence",  # capability_id matches the step's capability
        CapabilityKind.LLM,
        tasks=["customer_analysis"],
    ))
    registry.register(llm)

    engine = TaskEngine(capability_registry=registry)
    result = engine.execute(TaskRequest(
        task_id="customer_analysis",
        input={"customer_description": "شركة تكنولوجيا"},
    ))
    assert result.status is TaskStatus.COMPLETED
    assert "customer_intelligence" in result.executed_capabilities
    # capability output surfaces in the aggregate.
    assert "customer_intelligence" in result.output
    assert "text" in result.output["customer_intelligence"]


def test_executor_registry_marks_failed_when_capability_missing():
    registry = CapabilityRegistry()  # empty
    engine = TaskEngine(capability_registry=registry)
    result = engine.execute(TaskRequest(
        task_id="customer_analysis",
        input={"customer_description": "شركة"},
    ))
    # No capability found → NEEDS_REVIEW because all steps failed to bind.
    assert result.status is TaskStatus.NEEDS_REVIEW
    assert result.failed_capabilities == ["customer_intelligence"]


def test_executor_registry_skips_disabled_capability():
    registry = CapabilityRegistry()
    llm = MockLLMCapability(_meta("customer_intelligence", CapabilityKind.LLM, tasks=["customer_analysis"]))
    llm.disable()
    registry.register(llm)
    engine = TaskEngine(capability_registry=registry)
    result = engine.execute(TaskRequest(
        task_id="customer_analysis",
        input={"customer_description": "شركة"},
    ))
    assert result.status is TaskStatus.NEEDS_REVIEW
    assert "customer_intelligence" in result.failed_capabilities


def test_executor_runner_takes_precedence_over_registry():
    """Epic 1 runner path MUST continue to work even when a registry is bound."""
    registry = build_default_mock_registry()
    engine = TaskEngine(capability_registry=registry)

    def hand_written_runner(context, plan):
        return {
            "decision": "RUNNER_TOOK_OVER",
            "next_actions": ["hand-1"],
            "confidence": 91.0,
            "_executed_capabilities": ["customer_intelligence"],
        }

    result = engine.execute(
        TaskRequest(task_id="customer_analysis", input={"customer_description": "x"}),
        runner=hand_written_runner,
    )
    assert result.status is TaskStatus.COMPLETED
    assert result.output["decision"] == "RUNNER_TOOK_OVER"
    assert result.confidence == 91.0


def test_executor_registry_multi_capability_growth_strategy_smoke():
    """
    growth_strategy declares 7 capabilities. Register a matching capability
    per step and confirm all fire and confidence averages out.
    """
    registry = CapabilityRegistry()
    caps = [
        "customer_intelligence",
        "market_intelligence",
        "recommendation_intelligence",
        "sales_intelligence",
        "campaign_intelligence",
        "content_intelligence",
        "growth_intelligence",
    ]
    for cid in caps:
        registry.register(MockLLMCapability(_meta(cid, CapabilityKind.LLM, tasks=["growth_strategy"])))
    engine = TaskEngine(capability_registry=registry)
    result = engine.execute(TaskRequest(
        task_id="growth_strategy",
        input={"request_text": "نمو", "sector": "المطاعم"},
    ))
    assert result.status is TaskStatus.COMPLETED
    assert set(result.executed_capabilities) == set(caps)
    # confidence averaged across mocks = 82 exactly (all mock LLMs return 82)
    assert abs(result.confidence - 82.0) < 0.001


def test_epic1_runner_path_still_produces_completed_without_registry():
    """Explicit Epic-1 compatibility test — no registry bound at all."""
    engine = TaskEngine()  # nothing wired
    result = engine.execute(TaskRequest(
        task_id="customer_analysis",
        input={"customer_description": "x"},
    ))
    assert result.status is TaskStatus.COMPLETED
    assert "customer_intelligence" in result.executed_capabilities


# ── Future readiness ─────────────────────────────────────────────────────────
def test_future_openai_style_adapter_slots_in_via_llm_interface():
    """
    Prove that a *future* provider (OpenAI / Gemini / Claude) plugs in by
    subclassing LLMCapability. No engine change required. No API key used.
    """

    class FutureOpenAILikeAdapter(LLMCapability):  # NAME ONLY — no external calls
        def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
            # In the real world this would call the provider SDK. Here we
            # stub it — the test asserts on the plumbing, not the provider.
            return {"text": f"future::{prompt}", "_confidence": 95.0}

    adapter = FutureOpenAILikeAdapter(_meta(
        "future.provider",
        CapabilityKind.LLM,
        tasks=["customer_analysis"],
        provider="openai-like",
    ))
    registry = CapabilityRegistry()
    registry.register(adapter)
    # Even though the capability_id doesn't match the step name, the executor's
    # fallback (resolve_first for the task) still binds it.
    resolved = registry.resolve_first(kind=CapabilityKind.LLM, task_id="customer_analysis")
    assert resolved is adapter
    # And it executes cleanly via the same runtime.
    response = adapter.execute(CapabilityRequest(payload={"prompt": "hi"}))
    assert response.confidence == 95.0
    assert "future::hi" in response.output["text"]
