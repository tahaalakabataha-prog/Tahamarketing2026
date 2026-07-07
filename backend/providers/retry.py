"""
Provider Retry Policy.

Pure, side-effect-free policy object. Given an attempt number and a last
response, decides whether the router should retry.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from .contracts import ProviderResponse, ProviderStatus


@dataclass
class ProviderRetryPolicy:
    max_attempts: int = 3
    initial_backoff_ms: float = 50.0
    backoff_multiplier: float = 2.0
    max_backoff_ms: float = 5000.0
    retry_on_offline: bool = True
    retry_on_degraded: bool = False
    sleeper: Optional[Callable[[float], None]] = None  # injectable for tests

    def should_retry(self, attempt: int, response: Optional[ProviderResponse]) -> bool:
        if attempt >= self.max_attempts:
            return False
        if response is None:
            return True  # transient — retry
        if response.status == ProviderStatus.OFFLINE:
            return self.retry_on_offline
        if response.status == ProviderStatus.DEGRADED and response.error:
            return self.retry_on_degraded or attempt < 2
        return False

    def backoff_ms(self, attempt: int) -> float:
        ms = self.initial_backoff_ms * (self.backoff_multiplier ** max(0, attempt - 1))
        return min(ms, self.max_backoff_ms)

    def wait(self, attempt: int) -> None:
        ms = self.backoff_ms(attempt)
        if self.sleeper is not None:
            self.sleeper(ms / 1000.0)
        else:
            time.sleep(ms / 1000.0)
