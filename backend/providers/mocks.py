"""
Mock Providers.

Concept-only stand-ins for OpenAI / Gemini / Claude / OpenRouter / Local.
None of these classes import an SDK, contact a network, or read an API key.
They exist to prove the runtime works end-to-end and to serve as reference
templates for real adapters.

Every mock inherits from `BaseProvider` and implements `_execute()` — the
same seam a real adapter uses.
"""
from __future__ import annotations

from typing import Any, Dict

from .base import BaseProvider
from .contracts import (
    PricingSpec,
    ProviderCapabilityKind,
    ProviderMetadata,
    ProviderRequest,
    ProviderStatus,
)
from .registry import ProviderRegistry


# ── Mock OpenAI ──────────────────────────────────────────────────────────────
class MockOpenAIProvider(BaseProvider):
    def __init__(self, metadata: ProviderMetadata | None = None) -> None:
        meta = metadata or ProviderMetadata(
            id="mock.openai",
            provider="openai",
            models=["mock-gpt-4o", "mock-gpt-4o-mini"],
            supported_capabilities=[
                ProviderCapabilityKind.LLM,
                ProviderCapabilityKind.VISION,
                ProviderCapabilityKind.EMBEDDING,
                ProviderCapabilityKind.IMAGE,
                ProviderCapabilityKind.AUDIO,
                ProviderCapabilityKind.TOOL,
            ],
            pricing=PricingSpec(per_1k_input_tokens=0.005, per_1k_output_tokens=0.015, per_image=0.04),
            context_window=128000,
            streaming=True, vision=True, tools=True,
            priority=10, max_rps=20.0,
            description="Deterministic mock for the OpenAI provider surface.",
        )
        super().__init__(meta)

    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        text = f"[mock:openai:{request.model or self._metadata.models[0]}] {prompt[:120]}"
        return {"text": text, "_input_tokens": max(1, len(prompt.split())), "_output_tokens": 16}


# ── Mock Gemini ──────────────────────────────────────────────────────────────
class MockGeminiProvider(BaseProvider):
    def __init__(self, metadata: ProviderMetadata | None = None) -> None:
        meta = metadata or ProviderMetadata(
            id="mock.gemini",
            provider="gemini",
            models=["mock-gemini-2.5-flash", "mock-gemini-2.5-pro"],
            supported_capabilities=[
                ProviderCapabilityKind.LLM,
                ProviderCapabilityKind.VISION,
                ProviderCapabilityKind.IMAGE,
                ProviderCapabilityKind.TOOL,
            ],
            pricing=PricingSpec(per_1k_input_tokens=0.002, per_1k_output_tokens=0.006, per_image=0.02),
            context_window=1000000,
            streaming=True, vision=True, tools=True,
            priority=20, max_rps=30.0,
            description="Deterministic mock for the Gemini provider surface.",
        )
        super().__init__(meta)

    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        return {"text": f"[mock:gemini] {prompt[:120]}", "_input_tokens": 8, "_output_tokens": 12}


# ── Mock Claude ──────────────────────────────────────────────────────────────
class MockClaudeProvider(BaseProvider):
    def __init__(self, metadata: ProviderMetadata | None = None) -> None:
        meta = metadata or ProviderMetadata(
            id="mock.claude",
            provider="claude",
            models=["mock-claude-sonnet-4.6"],
            supported_capabilities=[
                ProviderCapabilityKind.LLM,
                ProviderCapabilityKind.VISION,
                ProviderCapabilityKind.TOOL,
            ],
            pricing=PricingSpec(per_1k_input_tokens=0.008, per_1k_output_tokens=0.024),
            context_window=200000,
            streaming=True, vision=True, tools=True,
            priority=15, max_rps=15.0,
            description="Deterministic mock for the Claude provider surface.",
        )
        super().__init__(meta)

    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        return {"text": f"[mock:claude] {prompt[:120]}", "_input_tokens": 10, "_output_tokens": 20}


# ── Mock OpenRouter ─────────────────────────────────────────────────────────
class MockOpenRouterProvider(BaseProvider):
    def __init__(self, metadata: ProviderMetadata | None = None) -> None:
        meta = metadata or ProviderMetadata(
            id="mock.openrouter",
            provider="openrouter",
            models=["mock-openrouter-any"],
            supported_capabilities=[
                ProviderCapabilityKind.LLM,
                ProviderCapabilityKind.VISION,
                ProviderCapabilityKind.TOOL,
            ],
            pricing=PricingSpec(per_1k_input_tokens=0.003, per_1k_output_tokens=0.009),
            context_window=200000,
            streaming=True, vision=True, tools=True,
            priority=25, max_rps=25.0,
            description="Deterministic mock for the OpenRouter provider surface.",
        )
        super().__init__(meta)

    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        return {"text": f"[mock:openrouter] {prompt[:120]}", "_input_tokens": 12, "_output_tokens": 24}


# ── Mock Local ──────────────────────────────────────────────────────────────
class MockLocalProvider(BaseProvider):
    def __init__(self, metadata: ProviderMetadata | None = None) -> None:
        meta = metadata or ProviderMetadata(
            id="mock.local",
            provider="local",
            models=["mock-local-7b", "mock-local-13b"],
            supported_capabilities=[
                ProviderCapabilityKind.LLM,
                ProviderCapabilityKind.EMBEDDING,
            ],
            pricing=PricingSpec(),  # local models = zero abstract cost
            context_window=8192,
            streaming=False, vision=False, tools=False,
            priority=50, max_rps=5.0,
            description="Deterministic mock for a Local (on-prem) provider surface.",
        )
        super().__init__(meta)

    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        prompt = str(request.payload.get("prompt", ""))
        return {"text": f"[mock:local] {prompt[:120]}", "_input_tokens": 5, "_output_tokens": 10}


# ─────────────────────────────────────────────────────────────────────────────
# Convenience: pre-built registry with the five mock providers registered.
# ─────────────────────────────────────────────────────────────────────────────
def build_default_mock_provider_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register(MockOpenAIProvider())
    registry.register(MockGeminiProvider())
    registry.register(MockClaudeProvider())
    registry.register(MockOpenRouterProvider())
    registry.register(MockLocalProvider())
    # sanity: all default to HEALTHY
    for provider in registry.list():
        provider.set_status(ProviderStatus.HEALTHY)
    return registry
