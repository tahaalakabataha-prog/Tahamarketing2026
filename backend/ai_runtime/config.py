"""
AI Runtime — Configuration & Runtime Settings.

Everything the runtime needs (keys, defaults, budgets, feature flags) is
resolved here from environment variables. No secrets are ever hardcoded.
The `RuntimeSettings` singleton is safe to import at module load time —
missing keys never raise; providers simply mark themselves OFFLINE.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional


def _env(key: str, default: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(key)
    if value is None or value == "":
        return default
    return value


def _env_int(key: str, default: int) -> int:
    raw = _env(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def _env_float(key: str, default: float) -> float:
    raw = _env(key)
    if raw is None:
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _env_bool(key: str, default: bool) -> bool:
    raw = _env(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ProviderCredentials:
    """Per-provider credentials + endpoint overrides (all optional)."""

    provider_id: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    organization: Optional[str] = None
    default_model: Optional[str] = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)


@dataclass(frozen=True)
class RuntimeSettings:
    """
    Immutable runtime configuration. Loaded once from environment.
    Access via `get_settings()`; refresh with `reload_settings()`.
    """

    # ── credentials ──
    openai: ProviderCredentials
    anthropic: ProviderCredentials
    gemini: ProviderCredentials
    openrouter: ProviderCredentials
    emergent_llm_key: Optional[str]

    # ── default models per provider ──
    default_models: Dict[str, str]

    # ── routing / selection ──
    default_provider: str
    fallback_order: List[str]
    strategy: str  # "priority" | "cost" | "latency"

    # ── budgets ──
    max_input_tokens: int
    max_output_tokens: int
    default_temperature: float
    request_timeout_seconds: float

    # ── reliability ──
    retry_attempts: int
    retry_backoff_base: float
    retry_backoff_max: float

    # ── observability ──
    cache_enabled: bool
    cache_ttl_seconds: int
    cache_max_entries: int
    logging_enabled: bool
    log_max_entries: int
    monitoring_window_seconds: int

    # ── safety ──
    daily_cost_budget_usd: float
    per_request_cost_ceiling_usd: float


def _load_settings() -> RuntimeSettings:
    return RuntimeSettings(
        openai=ProviderCredentials(
            provider_id="openai",
            api_key=_env("OPENAI_API_KEY"),
            base_url=_env("OPENAI_BASE_URL"),
            organization=_env("OPENAI_ORG_ID"),
            default_model=_env("OPENAI_DEFAULT_MODEL", "gpt-4o-mini"),
        ),
        anthropic=ProviderCredentials(
            provider_id="anthropic",
            api_key=_env("ANTHROPIC_API_KEY"),
            base_url=_env("ANTHROPIC_BASE_URL"),
            default_model=_env("ANTHROPIC_DEFAULT_MODEL", "claude-sonnet-4-5-20250929"),
        ),
        gemini=ProviderCredentials(
            provider_id="gemini",
            api_key=_env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY"),
            default_model=_env("GEMINI_DEFAULT_MODEL", "gemini-2.5-flash"),
        ),
        openrouter=ProviderCredentials(
            provider_id="openrouter",
            api_key=_env("OPENROUTER_API_KEY"),
            base_url=_env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            default_model=_env("OPENROUTER_DEFAULT_MODEL", "openai/gpt-4o-mini"),
        ),
        emergent_llm_key=_env("EMERGENT_LLM_KEY"),
        default_models={
            "openai": _env("OPENAI_DEFAULT_MODEL", "gpt-4o-mini"),
            "anthropic": _env("ANTHROPIC_DEFAULT_MODEL", "claude-sonnet-4-5-20250929"),
            "gemini": _env("GEMINI_DEFAULT_MODEL", "gemini-2.5-flash"),
            "openrouter": _env("OPENROUTER_DEFAULT_MODEL", "openai/gpt-4o-mini"),
        },
        default_provider=_env("AI_RUNTIME_DEFAULT_PROVIDER", "openai"),
        fallback_order=[
            item.strip()
            for item in (_env("AI_RUNTIME_FALLBACK_ORDER", "openai,anthropic,gemini,openrouter") or "").split(",")
            if item.strip()
        ],
        strategy=_env("AI_RUNTIME_STRATEGY", "priority"),
        max_input_tokens=_env_int("AI_RUNTIME_MAX_INPUT_TOKENS", 16_000),
        max_output_tokens=_env_int("AI_RUNTIME_MAX_OUTPUT_TOKENS", 2_048),
        default_temperature=_env_float("AI_RUNTIME_DEFAULT_TEMPERATURE", 0.4),
        request_timeout_seconds=_env_float("AI_RUNTIME_REQUEST_TIMEOUT", 60.0),
        retry_attempts=_env_int("AI_RUNTIME_RETRY_ATTEMPTS", 3),
        retry_backoff_base=_env_float("AI_RUNTIME_RETRY_BACKOFF_BASE", 0.5),
        retry_backoff_max=_env_float("AI_RUNTIME_RETRY_BACKOFF_MAX", 8.0),
        cache_enabled=_env_bool("AI_RUNTIME_CACHE_ENABLED", True),
        cache_ttl_seconds=_env_int("AI_RUNTIME_CACHE_TTL", 900),
        cache_max_entries=_env_int("AI_RUNTIME_CACHE_MAX_ENTRIES", 512),
        logging_enabled=_env_bool("AI_RUNTIME_LOGGING_ENABLED", False),
        log_max_entries=_env_int("AI_RUNTIME_LOG_MAX_ENTRIES", 1_000),
        monitoring_window_seconds=_env_int("AI_RUNTIME_MONITORING_WINDOW", 3_600),
        daily_cost_budget_usd=_env_float("AI_RUNTIME_DAILY_BUDGET_USD", 25.0),
        per_request_cost_ceiling_usd=_env_float("AI_RUNTIME_REQUEST_CEILING_USD", 1.0),
    )


_settings_singleton: RuntimeSettings = _load_settings()


def get_settings() -> RuntimeSettings:
    """Return the current runtime settings snapshot."""
    return _settings_singleton


def reload_settings() -> RuntimeSettings:
    """Force re-read from environment (for tests / hot-reload of secrets)."""
    global _settings_singleton
    _settings_singleton = _load_settings()
    return _settings_singleton


def configured_provider_ids() -> List[str]:
    """Return provider IDs that have a real API key set."""
    settings = get_settings()
    configured: List[str] = []
    for creds in (settings.openai, settings.anthropic, settings.gemini, settings.openrouter):
        if creds.is_configured:
            configured.append(creds.provider_id)
    if settings.emergent_llm_key:
        # Emergent LLM key covers openai/anthropic/gemini text + gpt-image-1 + whisper.
        for pid in ("openai", "anthropic", "gemini"):
            if pid not in configured:
                configured.append(pid)
    return configured
