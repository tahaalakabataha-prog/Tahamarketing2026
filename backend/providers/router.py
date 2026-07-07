"""
Provider Router — composes Selector + Fallback + Retry + RateLimiter +
HealthManager into a single high-level entrypoint. Provider-agnostic and
free of any real SDK.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .base import BaseProvider
from .contracts import (
    ProviderCapabilityKind,
    ProviderRequest,
    ProviderResponse,
    ProviderStatus,
    RoutingStrategy,
)
from .fallback import ProviderFallbackManager
from .health import ProviderHealthManager
from .rate_limiter import ProviderRateLimiter
from .registry import ProviderRegistry
from .retry import ProviderRetryPolicy
from .selector import ProviderSelector


@dataclass
class RouterResult:
    """The outcome of a route(request) call — includes trace metadata."""

    response: ProviderResponse
    attempts: List[str]  # provider_ids tried, in order
    retries_per_provider: dict  # provider_id -> retries used


class ProviderRouter:
    def __init__(
        self,
        registry: ProviderRegistry,
        selector: Optional[ProviderSelector] = None,
        fallback: Optional[ProviderFallbackManager] = None,
        retry_policy: Optional[ProviderRetryPolicy] = None,
        rate_limiter: Optional[ProviderRateLimiter] = None,
        health_manager: Optional[ProviderHealthManager] = None,
        default_strategy: RoutingStrategy = RoutingStrategy.HEALTH_AWARE,
    ) -> None:
        self.registry = registry
        self.selector = selector or ProviderSelector(registry)
        self.fallback = fallback or ProviderFallbackManager()
        self.retry_policy = retry_policy or ProviderRetryPolicy()
        self.rate_limiter = rate_limiter or ProviderRateLimiter()
        self.health_manager = health_manager or ProviderHealthManager(registry)
        self.default_strategy = default_strategy

    def route(
        self,
        request: ProviderRequest,
        strategy: Optional[RoutingStrategy] = None,
    ) -> RouterResult:
        candidates = self.selector.candidates(request, strategy=strategy or self.default_strategy)
        if not candidates:
            return RouterResult(
                response=ProviderResponse(
                    request_id=request.request_id,
                    provider_id="",
                    provider="",
                    capability=request.capability,
                    status=ProviderStatus.OFFLINE,
                    error="No provider is available for the requested capability.",
                ),
                attempts=[],
                retries_per_provider={},
            )
        retries_per_provider: dict = {}

        def _execute(provider: BaseProvider, req: ProviderRequest) -> ProviderResponse:
            """Retry-aware, rate-limited execution against a single provider."""
            attempt = 1
            last_response: Optional[ProviderResponse] = None
            while True:
                decision = self.rate_limiter.check(provider.id, provider.metadata.max_rps)
                if not decision.allowed:
                    last_response = ProviderResponse(
                        request_id=req.request_id,
                        provider_id=provider.id,
                        provider=provider.name,
                        capability=req.capability,
                        status=ProviderStatus.DEGRADED,
                        error=decision.reason,
                    )
                    break
                self.rate_limiter.register(provider.id)
                response = provider.execute(req)
                response.retry_count = attempt - 1
                last_response = response
                if response.status == ProviderStatus.HEALTHY and not response.error:
                    break
                if not self.retry_policy.should_retry(attempt, response):
                    break
                self.retry_policy.wait(attempt)
                attempt += 1
            retries_per_provider[provider.id] = (attempt - 1)
            return last_response  # type: ignore[return-value]

        outcome = self.fallback.run(candidates, request, _execute)
        return RouterResult(
            response=outcome.response,
            attempts=outcome.attempts,
            retries_per_provider=retries_per_provider,
        )

    # ── convenience introspection ──
    def summary(self) -> dict:
        return {
            "registry": self.registry.summary(),
            "aggregate_health": self.health_manager.aggregate().model_dump(mode="json"),
            "default_strategy": self.default_strategy.value,
        }

    def route_by_capability(
        self,
        capability: ProviderCapabilityKind,
        payload: dict,
        strategy: Optional[RoutingStrategy] = None,
    ) -> RouterResult:
        """Sugar: build a minimal request and route it."""
        return self.route(
            ProviderRequest(capability=capability, payload=payload),
            strategy=strategy,
        )
