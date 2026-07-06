"""
Capability Runtime — V2 foundation, layered on top of the Task Engine.

This package is intentionally provider-agnostic. It defines the shape and
lifecycle of capabilities (LLM, Image, Vision, PDF, Audio, Embedding, Tool)
without importing or mentioning any concrete provider (OpenAI / Gemini /
Claude / OpenRouter / …). A future adapter can implement one of the
interfaces here and become executable without any change to the Task Engine
itself.

Public surface:
    · CapabilityStatus / CapabilityKind
    · CapabilityRequest / CapabilityResponse / CapabilityMetadata / HealthCheckResult
    · BaseCapability (abstract)
    · Kind-specific abstract interfaces
    · CapabilityRegistry / CapabilityFactory
    · MockCapability + built-in mock instances for tests
"""
from .base import BaseCapability
from .contracts import (
    CapabilityKind,
    CapabilityMetadata,
    CapabilityRequest,
    CapabilityResponse,
    CapabilityStatus,
    HealthCheckResult,
)
from .factory import CapabilityFactory
from .interfaces import (
    AudioCapability,
    EmbeddingCapability,
    ImageCapability,
    LLMCapability,
    PDFCapability,
    ToolCapability,
    VisionCapability,
)
from .mocks import (
    MockAudioCapability,
    MockEmbeddingCapability,
    MockImageCapability,
    MockLLMCapability,
    MockPDFCapability,
    MockToolCapability,
    MockVisionCapability,
    build_default_mock_registry,
)
from .registry import CapabilityRegistry

__all__ = [
    "AudioCapability",
    "BaseCapability",
    "CapabilityFactory",
    "CapabilityKind",
    "CapabilityMetadata",
    "CapabilityRegistry",
    "CapabilityRequest",
    "CapabilityResponse",
    "CapabilityStatus",
    "EmbeddingCapability",
    "HealthCheckResult",
    "ImageCapability",
    "LLMCapability",
    "MockAudioCapability",
    "MockEmbeddingCapability",
    "MockImageCapability",
    "MockLLMCapability",
    "MockPDFCapability",
    "MockToolCapability",
    "MockVisionCapability",
    "PDFCapability",
    "ToolCapability",
    "VisionCapability",
    "build_default_mock_registry",
]
