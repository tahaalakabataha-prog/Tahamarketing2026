"""
AI Runtime — Retry policy.

Wraps a single provider call with exponential-backoff retries for a
whitelist of transient error signatures (rate limits, connection errors,
5xx). Deterministic wall-clock time is passed by the caller so tests can
inject a fake clock.
"""
from __future__ import annotations

import random
import time
from typing import Callable, Iterable, Optional


_TRANSIENT_MARKERS: Iterable[str] = (
    "rate_limit",
    "rate limit",
    "429",
    "500",
    "502",
    "503",
    "504",
    "timeout",
    "timed out",
    "temporarily unavailable",
    "connection error",
    "connection reset",
    "connection aborted",
    "overloaded",
    "resource_exhausted",
    "service unavailable",
    "internal server error",
)


def is_transient(error_message: str) -> bool:
    if not error_message:
        return False
    lowered = error_message.lower()
    return any(marker in lowered for marker in _TRANSIENT_MARKERS)


class RetryPolicy:
    def __init__(
        self,
        *,
        attempts: int = 3,
        backoff_base: float = 0.5,
        backoff_max: float = 8.0,
        jitter: float = 0.2,
        sleeper: Optional[Callable[[float], None]] = None,
    ) -> None:
        self.attempts = max(1, int(attempts))
        self.backoff_base = max(0.0, float(backoff_base))
        self.backoff_max = max(self.backoff_base, float(backoff_max))
        self.jitter = max(0.0, float(jitter))
        self._sleep = sleeper or time.sleep

    def next_delay(self, attempt: int) -> float:
        """attempt is 1-indexed. Returns seconds to wait before next try."""
        exponential = self.backoff_base * (2 ** max(0, attempt - 1))
        capped = min(exponential, self.backoff_max)
        if self.jitter <= 0:
            return capped
        jitter_span = capped * self.jitter
        return max(0.0, capped + random.uniform(-jitter_span, jitter_span))

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            self._sleep(seconds)
