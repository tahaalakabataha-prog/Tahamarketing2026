"""
Brain Framework — Configuration.

All framework-level tunables come from env vars. Anything a downstream
component needs to configure at boot lives here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional


def _env(key: str, default: Optional[str] = None) -> Optional[str]:
    v = os.environ.get(key)
    return v if v else default


def _env_int(key: str, default: int) -> int:
    try:
        return int(_env(key)) if _env(key) is not None else default
    except (TypeError, ValueError):
        return default


def _env_float(key: str, default: float) -> float:
    try:
        return float(_env(key)) if _env(key) is not None else default
    except (TypeError, ValueError):
        return default


def _env_bool(key: str, default: bool) -> bool:
    raw = _env(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(key: str, default: List[str]) -> List[str]:
    raw = _env(key)
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class BrainFrameworkSettings:
    # discovery
    brains_root: str
    discovery_include: List[str]
    discovery_exclude: List[str]
    auto_discover_on_boot: bool
    auto_register_to_executive: bool

    # lifecycle
    startup_timeout_seconds: float
    request_timeout_seconds: float
    max_consecutive_failures_before_pause: int

    # queue / scheduler
    queue_max_size: int
    scheduler_tick_seconds: float
    max_concurrent_executions: int

    # collaboration
    default_collaboration_strategy: str        # "aggregate" | "vote" | "first_success"
    conflict_confidence_gap: float             # minimum gap to declare a clear winner

    # observability
    metrics_window_seconds: int
    monitoring_alert_error_rate: float
    logs_max_entries: int
    bus_buffer_size: int


def _load() -> BrainFrameworkSettings:
    return BrainFrameworkSettings(
        brains_root=_env("BRAINS_ROOT", "/app/backend/brains") or "/app/backend/brains",
        discovery_include=_env_list("BRAINS_DISCOVERY_INCLUDE", []),
        discovery_exclude=_env_list("BRAINS_DISCOVERY_EXCLUDE", ["__pycache__", ".git", "tests"]),
        auto_discover_on_boot=_env_bool("BRAINS_AUTO_DISCOVER", True),
        auto_register_to_executive=_env_bool("BRAINS_AUTO_REGISTER_EXECUTIVE", True),
        startup_timeout_seconds=_env_float("BRAINS_STARTUP_TIMEOUT", 15.0),
        request_timeout_seconds=_env_float("BRAINS_REQUEST_TIMEOUT", 60.0),
        max_consecutive_failures_before_pause=_env_int("BRAINS_MAX_FAILURES_PAUSE", 5),
        queue_max_size=_env_int("BRAINS_QUEUE_MAX", 500),
        scheduler_tick_seconds=_env_float("BRAINS_SCHEDULER_TICK", 0.05),
        max_concurrent_executions=_env_int("BRAINS_MAX_CONCURRENCY", 4),
        default_collaboration_strategy=_env("BRAINS_DEFAULT_COLLAB", "aggregate") or "aggregate",
        conflict_confidence_gap=_env_float("BRAINS_CONFLICT_GAP", 0.15),
        metrics_window_seconds=_env_int("BRAINS_METRICS_WINDOW", 3600),
        monitoring_alert_error_rate=_env_float("BRAINS_ALERT_ERROR_RATE", 0.25),
        logs_max_entries=_env_int("BRAINS_LOGS_MAX", 1000),
        bus_buffer_size=_env_int("BRAINS_BUS_BUFFER", 500),
    )


_settings = _load()


def get_settings() -> BrainFrameworkSettings:
    return _settings


def reload_settings() -> BrainFrameworkSettings:
    global _settings
    _settings = _load()
    return _settings
