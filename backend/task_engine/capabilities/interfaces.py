"""
Kind-specific abstract interfaces.

Each interface is a thin ABC on top of `BaseCapability` that adds a single
domain method. This is where a future OpenAI / Gemini / Claude adapter
plugs in — by subclassing `LLMCapability` and implementing `generate()`,
for example. The engine still only calls `execute()` — the domain method is
a convenience for concrete adapters.
"""
from __future__ import annotations

from abc import abstractmethod
from typing import Any, Dict, List

from .base import BaseCapability
from .contracts import CapabilityKind, CapabilityRequest


class LLMCapability(BaseCapability):
    """Text generation / completion / chat."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.LLM, "LLMCapability requires kind=LLM"
        super().__init__(metadata)

    @abstractmethod
    def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
        """Generate text. Concrete adapter maps to provider API."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        options = {k: v for k, v in request.payload.items() if k != "prompt"}
        return self.generate(prompt, **options)


class ImageCapability(BaseCapability):
    """Image generation / editing."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.IMAGE, "ImageCapability requires kind=IMAGE"
        super().__init__(metadata)

    @abstractmethod
    def render(self, prompt: str, **options: Any) -> Dict[str, Any]:
        """Render an image. Returns dict containing e.g. `asset_url`."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        options = {k: v for k, v in request.payload.items() if k != "prompt"}
        return self.render(prompt, **options)


class VisionCapability(BaseCapability):
    """Image understanding / captioning / OCR / analysis."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.VISION, "VisionCapability requires kind=VISION"
        super().__init__(metadata)

    @abstractmethod
    def analyze(self, image_ref: str, **options: Any) -> Dict[str, Any]:
        """Analyze an image referenced by URL / path / base64."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        image_ref = str(request.payload.get("image_ref", ""))
        options = {k: v for k, v in request.payload.items() if k != "image_ref"}
        return self.analyze(image_ref, **options)


class PDFCapability(BaseCapability):
    """PDF ingestion / parsing / summarisation."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.PDF, "PDFCapability requires kind=PDF"
        super().__init__(metadata)

    @abstractmethod
    def parse(self, document_ref: str, **options: Any) -> Dict[str, Any]:
        """Parse a PDF referenced by URL / path / base64."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        document_ref = str(request.payload.get("document_ref", ""))
        options = {k: v for k, v in request.payload.items() if k != "document_ref"}
        return self.parse(document_ref, **options)


class AudioCapability(BaseCapability):
    """Speech-to-text / text-to-speech."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.AUDIO, "AudioCapability requires kind=AUDIO"
        super().__init__(metadata)

    @abstractmethod
    def process(self, audio_ref: str, **options: Any) -> Dict[str, Any]:
        """Process an audio artifact (transcribe or synthesize)."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        audio_ref = str(request.payload.get("audio_ref", ""))
        options = {k: v for k, v in request.payload.items() if k != "audio_ref"}
        return self.process(audio_ref, **options)


class EmbeddingCapability(BaseCapability):
    """Vector embeddings for arbitrary text."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.EMBEDDING, "EmbeddingCapability requires kind=EMBEDDING"
        super().__init__(metadata)

    @abstractmethod
    def embed(self, texts: List[str], **options: Any) -> Dict[str, Any]:
        """Return `{ "vectors": List[List[float]] }` for the given texts."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        texts = request.payload.get("texts") or []
        if isinstance(texts, str):
            texts = [texts]
        options = {k: v for k, v in request.payload.items() if k != "texts"}
        return self.embed(list(texts), **options)


class ToolCapability(BaseCapability):
    """Arbitrary deterministic tool call (calculator, search, code exec, ...)."""

    def __init__(self, metadata) -> None:  # type: ignore[no-untyped-def]
        assert metadata.kind == CapabilityKind.TOOL, "ToolCapability requires kind=TOOL"
        super().__init__(metadata)

    @abstractmethod
    def invoke(self, tool_name: str, arguments: Dict[str, Any], **options: Any) -> Dict[str, Any]:
        """Invoke a named tool with structured arguments."""

    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        tool_name = str(request.payload.get("tool_name", ""))
        arguments = request.payload.get("arguments") or {}
        options = {k: v for k, v in request.payload.items() if k not in {"tool_name", "arguments"}}
        return self.invoke(tool_name, dict(arguments), **options)
