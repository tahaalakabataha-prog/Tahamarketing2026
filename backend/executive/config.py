"""
Executive Intelligence — Configuration.

Loaded from environment at boot. Every threshold, budget, and toggle used
across the Executive layer flows from here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional


def _env(key: str, default: Optional[str] = None) -> Optional[str]:
    value = os.environ.get(key)
    return value if value else default


def _env_int(key: str, default: int) -> int:
    raw = _env(key)
    try:
        return int(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default


def _env_float(key: str, default: float) -> float:
    raw = _env(key)
    try:
        return float(raw) if raw is not None else default
    except (TypeError, ValueError):
        return default


def _env_bool(key: str, default: bool) -> bool:
    raw = _env(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ExecutiveSettings:
    # quality thresholds
    quality_threshold: float
    auto_approve_threshold: float
    reject_below_threshold: float

    # retry
    max_retry_attempts: int
    retry_on_quality_below: float

    # planning
    max_plan_steps: int
    default_strategy: str

    # timeline / logs
    logs_max_entries: int
    events_max_entries: int
    session_ttl_seconds: int
    memory_scope_prefix: str

    # behaviour flags
    require_human_approval_for_high_risk: bool
    dry_run_default: bool
    persist_sessions: bool


def load_settings() -> ExecutiveSettings:
    return ExecutiveSettings(
        quality_threshold=_env_float("EXECUTIVE_QUALITY_THRESHOLD", 70.0),
        auto_approve_threshold=_env_float("EXECUTIVE_AUTO_APPROVE_THRESHOLD", 85.0),
        reject_below_threshold=_env_float("EXECUTIVE_REJECT_THRESHOLD", 40.0),
        max_retry_attempts=_env_int("EXECUTIVE_MAX_RETRIES", 2),
        retry_on_quality_below=_env_float("EXECUTIVE_RETRY_QUALITY", 60.0),
        max_plan_steps=_env_int("EXECUTIVE_MAX_PLAN_STEPS", 8),
        default_strategy=_env("EXECUTIVE_DEFAULT_STRATEGY", "standard") or "standard",
        logs_max_entries=_env_int("EXECUTIVE_LOGS_MAX", 1_000),
        events_max_entries=_env_int("EXECUTIVE_EVENTS_MAX", 2_000),
        session_ttl_seconds=_env_int("EXECUTIVE_SESSION_TTL", 3_600),
        memory_scope_prefix=_env("EXECUTIVE_MEMORY_PREFIX", "executive:") or "executive:",
        require_human_approval_for_high_risk=_env_bool("EXECUTIVE_REQUIRE_APPROVAL_HIGH_RISK", True),
        dry_run_default=_env_bool("EXECUTIVE_DRY_RUN_DEFAULT", False),
        persist_sessions=_env_bool("EXECUTIVE_PERSIST_SESSIONS", True),
    )


_settings: ExecutiveSettings = load_settings()


def get_settings() -> ExecutiveSettings:
    return _settings


def reload_settings() -> ExecutiveSettings:
    global _settings
    _settings = load_settings()
    return _settings
