"""
Provider Rate Limiter.

Simple, deterministic token-bucket / sliding-window hybrid, per-provider.
Provider-agnostic and free of external state — perfect for tests and safe
default for real deployments. Real deployments may swap in a shared
Redis-based limiter.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, Optional


@dataclass
class RateLimitDecision:
    allowed: bool
    reason: str = ""
    retry_after_ms: float = 0.0


class ProviderRateLimiter:
    """
    Sliding window of timestamps for the last N calls per provider. If the
    window contains ≥ `max_rps` calls in the last 1000 ms, the next call is
    rejected until the oldest slot ages out.
    """

    def __init__(self, clock: Optional[Callable[[], float]] = None) -> None:
        self._clock: Callable[[], float] = clock or time.monotonic
        self._windows: Dict[str, Deque[float]] = defaultdict(deque)
        self._overrides: Dict[str, float] = {}

    def configure(self, provider_id: str, max_rps: float) -> None:
        """Explicit per-provider override. Falls back to metadata.max_rps."""
        self._overrides[provider_id] = max_rps

    def check(self, provider_id: str, max_rps: float) -> RateLimitDecision:
        limit = self._overrides.get(provider_id, max_rps)
        if limit <= 0:
            return RateLimitDecision(allowed=True)
        now = self._clock()
        window = self._windows[provider_id]
        # evict everything older than 1 second
        while window and (now - window[0]) > 1.0:
            window.popleft()
        if len(window) >= limit:
            oldest = window[0]
            retry_after_ms = max(0.0, (1.0 - (now - oldest)) * 1000.0)
            return RateLimitDecision(
                allowed=False,
                reason=f"Rate limit exceeded for {provider_id} ({limit}/s).",
                retry_after_ms=retry_after_ms,
            )
        return RateLimitDecision(allowed=True)

    def register(self, provider_id: str) -> None:
        self._windows[provider_id].append(self._clock())

    def reset(self, provider_id: Optional[str] = None) -> None:
        if provider_id is None:
            self._windows.clear()
        else:
            self._windows.pop(provider_id, None)
