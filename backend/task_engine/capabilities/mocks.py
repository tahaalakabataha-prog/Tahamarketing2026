"""
Mock Capabilities — used exclusively in tests / dev to exercise the
runtime without any external API. They are deterministic and free of side
effects.

None of these mocks contact any provider. They exist to prove the runtime
works end-to-end and to serve as reference implementations for future real
adapters (OpenAI / Gemini / Claude / …).
"""
from __future__ import annotations

from typing import Any, Dict, List

from .contracts import CapabilityKind, CapabilityMetadata
from .interfaces import (
    AudioCapability,
    EmbeddingCapability,
    ImageCapability,
    LLMCapability,
    PDFCapability,
    ToolCapability,
    VisionCapability,
)
from .registry import CapabilityRegistry


def _meta(cid: str, kind: CapabilityKind, tasks: List[str], **overrides: Any) -> CapabilityMetadata:
    defaults: Dict[str, Any] = {
        "id": cid,
        "version": "mock-1.0",
        "kind": kind,
        "provider": "mock",
        "supported_tasks": tasks,
        "supported_modes": ["sync"],
        "cost_estimation": 0.0,
        "timeout": 5.0,
        "streaming_support": False,
        "tags": ["mock"],
        "description": f"Deterministic mock for {kind.value}.",
    }
    defaults.update(overrides)
    return CapabilityMetadata(**defaults)


class MockLLMCapability(LLMCapability):
    def __init__(self, metadata: CapabilityMetadata) -> None:
        super().__init__(metadata)

    def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
        return {
            "text": f"[mock:{self.id}] {prompt[:120]}",
            "tokens_used": len(prompt.split()),
            "_confidence": 82.0,
            "_cost": 0.0001,
        }


class MockImageCapability(ImageCapability):
    def render(self, prompt: str, **options: Any) -> Dict[str, Any]:
        return {
            "asset_url": f"mock://image/{self.id}/{abs(hash(prompt)) % 100000}",
            "width": options.get("width", 1024),
            "height": options.get("height", 1024),
            "_confidence": 78.0,
            "_cost": 0.001,
        }


class MockVisionCapability(VisionCapability):
    def analyze(self, image_ref: str, **options: Any) -> Dict[str, Any]:
        return {
            "labels": ["mock-label-a", "mock-label-b"],
            "caption": f"[mock:{self.id}] describes {image_ref[:40]}",
            "_confidence": 80.0,
        }


class MockPDFCapability(PDFCapability):
    def parse(self, document_ref: str, **options: Any) -> Dict[str, Any]:
        return {
            "pages": options.get("pages", 3),
            "text_snippets": [f"[mock:{self.id}] snippet-1", f"[mock:{self.id}] snippet-2"],
            "_confidence": 75.0,
        }


class MockAudioCapability(AudioCapability):
    def process(self, audio_ref: str, **options: Any) -> Dict[str, Any]:
        mode = options.get("mode", "stt")
        if mode == "tts":
            return {
                "asset_url": f"mock://audio/{self.id}/{abs(hash(audio_ref)) % 100000}.wav",
                "_confidence": 88.0,
            }
        return {
            "transcript": f"[mock:{self.id}] transcript for {audio_ref[:40]}",
            "language": options.get("language", "ar"),
            "_confidence": 84.0,
        }


class MockEmbeddingCapability(EmbeddingCapability):
    def embed(self, texts: List[str], **options: Any) -> Dict[str, Any]:
        dim = int(options.get("dimensions", 8))
        # Simple deterministic pseudo-embedding — never used for real similarity.
        vectors = [[float((abs(hash(t)) >> (i * 4)) % 100) / 100.0 for i in range(dim)] for t in texts]
        return {"vectors": vectors, "dimensions": dim, "_confidence": 70.0}


class MockToolCapability(ToolCapability):
    def invoke(self, tool_name: str, arguments: Dict[str, Any], **options: Any) -> Dict[str, Any]:
        return {
            "tool": tool_name,
            "arguments": arguments,
            "result": f"[mock:{self.id}] executed {tool_name}",
            "_confidence": 92.0,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Convenience: pre-built registry usable by tests and any dev workflow that
# needs a ready runtime without wiring anything.
# ─────────────────────────────────────────────────────────────────────────────
def build_default_mock_registry() -> CapabilityRegistry:
    registry = CapabilityRegistry()
    registry.register(MockLLMCapability(_meta(
        "mock.llm",
        CapabilityKind.LLM,
        tasks=[
            "customer_analysis",
            "market_analysis",
            "recommendation_generation",
            "growth_strategy",
            "content_generation",
            "sales_analysis",
            "campaign_analysis",
        ],
        streaming_support=True,
        supported_modes=["sync", "streaming"],
    )))
    registry.register(MockImageCapability(_meta(
        "mock.image", CapabilityKind.IMAGE, tasks=[], supported_modes=["sync", "async"],
    )))
    registry.register(MockVisionCapability(_meta(
        "mock.vision", CapabilityKind.VISION, tasks=[],
    )))
    registry.register(MockPDFCapability(_meta(
        "mock.pdf", CapabilityKind.PDF, tasks=[],
    )))
    registry.register(MockAudioCapability(_meta(
        "mock.audio", CapabilityKind.AUDIO, tasks=[], supported_modes=["sync", "streaming"],
    )))
    registry.register(MockEmbeddingCapability(_meta(
        "mock.embedding", CapabilityKind.EMBEDDING, tasks=[],
    )))
    registry.register(MockToolCapability(_meta(
        "mock.tool", CapabilityKind.TOOL, tasks=[],
    )))
    return registry
