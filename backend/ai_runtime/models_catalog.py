"""
AI Runtime — Model catalog & pricing.

Static, hand-curated pricing table for the models supported out of the box.
Numbers reflect public list prices at authoring time (USD per 1M tokens).
Updating this table changes cost estimations everywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str
    context_window: int
    max_output: int
    price_input_per_1m: float   # USD per 1M input tokens
    price_output_per_1m: float  # USD per 1M output tokens
    supports_tools: bool = True
    supports_vision: bool = False
    supports_json_mode: bool = True
    supports_streaming: bool = True
    tier: str = "balanced"      # "fast" | "balanced" | "premium"


CATALOG: Dict[str, ModelSpec] = {
    # ── OpenAI ──
    "openai/gpt-4o-mini": ModelSpec(
        "openai", "gpt-4o-mini", 128_000, 16_384, 0.15, 0.60,
        supports_vision=True, tier="fast",
    ),
    "openai/gpt-4o": ModelSpec(
        "openai", "gpt-4o", 128_000, 16_384, 2.50, 10.00,
        supports_vision=True, tier="balanced",
    ),
    "openai/gpt-4.1-mini": ModelSpec(
        "openai", "gpt-4.1-mini", 1_000_000, 32_768, 0.40, 1.60,
        supports_vision=True, tier="fast",
    ),
    "openai/gpt-4.1": ModelSpec(
        "openai", "gpt-4.1", 1_000_000, 32_768, 2.00, 8.00,
        supports_vision=True, tier="balanced",
    ),
    "openai/o4-mini": ModelSpec(
        "openai", "o4-mini", 200_000, 100_000, 1.10, 4.40,
        supports_tools=True, tier="premium",
    ),
    # ── Anthropic ──
    "anthropic/claude-haiku-4-5-20251001": ModelSpec(
        "anthropic", "claude-haiku-4-5-20251001", 200_000, 8_192, 1.00, 5.00,
        supports_vision=True, tier="fast",
    ),
    "anthropic/claude-sonnet-4-5-20250929": ModelSpec(
        "anthropic", "claude-sonnet-4-5-20250929", 200_000, 64_000, 3.00, 15.00,
        supports_vision=True, tier="balanced",
    ),
    "anthropic/claude-opus-4-5-20250929": ModelSpec(
        "anthropic", "claude-opus-4-5-20250929", 200_000, 32_000, 15.00, 75.00,
        supports_vision=True, tier="premium",
    ),
    # ── Gemini ──
    "gemini/gemini-2.5-flash": ModelSpec(
        "gemini", "gemini-2.5-flash", 1_000_000, 8_192, 0.30, 2.50,
        supports_vision=True, tier="fast",
    ),
    "gemini/gemini-2.5-pro": ModelSpec(
        "gemini", "gemini-2.5-pro", 2_000_000, 8_192, 1.25, 10.00,
        supports_vision=True, tier="balanced",
    ),
    # ── OpenRouter (mirrors upstream; prices vary — using conservative defaults) ──
    "openrouter/openai/gpt-4o-mini": ModelSpec(
        "openrouter", "openai/gpt-4o-mini", 128_000, 16_384, 0.15, 0.60,
        supports_vision=True, tier="fast",
    ),
    "openrouter/anthropic/claude-sonnet-4.5": ModelSpec(
        "openrouter", "anthropic/claude-sonnet-4.5", 200_000, 64_000, 3.00, 15.00,
        supports_vision=True, tier="balanced",
    ),
    "openrouter/google/gemini-2.5-flash": ModelSpec(
        "openrouter", "google/gemini-2.5-flash", 1_000_000, 8_192, 0.30, 2.50,
        supports_vision=True, tier="fast",
    ),
}


def spec_key(provider: str, model: str) -> str:
    return f"{provider}/{model}"


def get_spec(provider: str, model: str) -> Optional[ModelSpec]:
    return CATALOG.get(spec_key(provider, model))


def list_models(provider: Optional[str] = None) -> List[ModelSpec]:
    if provider is None:
        return list(CATALOG.values())
    return [spec for spec in CATALOG.values() if spec.provider == provider]


def compute_cost_usd(provider: str, model: str, input_tokens: int, output_tokens: int) -> float:
    """Deterministic cost computation. Returns 0.0 when spec missing."""
    spec = get_spec(provider, model)
    if spec is None:
        return 0.0
    return round(
        (input_tokens / 1_000_000.0) * spec.price_input_per_1m
        + (output_tokens / 1_000_000.0) * spec.price_output_per_1m,
        6,
    )
