"""
Provider Selector.

Given a request + strategy, produces an ordered list of candidates from
the registry that satisfy the constraints. No side effects, no execution.
"""
from __future__ import annotations

from typing import List, Optional

from .base import BaseProvider
from .contracts import (
    ProviderCapabilityKind,
    ProviderRequest,
    ProviderStatus,
    RoutingStrategy,
)
from .registry import ProviderRegistry


class ProviderSelector:
    def __init__(self, registry: ProviderRegistry) -> None:
        self.registry = registry

    def candidates(
        self,
        request: ProviderRequest,
        strategy: RoutingStrategy = RoutingStrategy.HEALTH_AWARE,
        exclude: Optional[List[str]] = None,
    ) -> List[BaseProvider]:
        """
        Return an ordered list of viable providers for the request. The
        ordering respects the strategy.
        """
        exclude_set = set(exclude or [])
        pool: List[BaseProvider] = []

        # Explicit provider_id trumps everything.
        if request.provider_id is not None:
            explicit = self.registry.get(request.provider_id)
            if explicit is not None and explicit.id not in exclude_set:
                pool.append(explicit)
        else:
            pool = [
                p for p in self.registry.list()
                if p.id not in exclude_set
                and p.supports(request.capability)
                and (request.model is None or request.model in p.metadata.models or not p.metadata.models)
            ]

        return self._order(pool, strategy)

    def pick(
        self,
        request: ProviderRequest,
        strategy: RoutingStrategy = RoutingStrategy.HEALTH_AWARE,
        exclude: Optional[List[str]] = None,
    ) -> Optional[BaseProvider]:
        ranked = self.candidates(request, strategy=strategy, exclude=exclude)
        return ranked[0] if ranked else None

    # ── ordering strategies ──
    def _order(self, pool: List[BaseProvider], strategy: RoutingStrategy) -> List[BaseProvider]:
        if not pool:
            return []
        if strategy == RoutingStrategy.PRIORITY:
            return sorted(pool, key=lambda p: (p.metadata.priority, p.id))
        if strategy == RoutingStrategy.LOWEST_COST:
            return sorted(
                pool,
                key=lambda p: (
                    p.metadata.pricing.per_1k_input_tokens
                    + p.metadata.pricing.per_1k_output_tokens
                    + p.metadata.pricing.per_image,
                    p.metadata.priority,
                    p.id,
                ),
            )
        # health-aware (default)
        rank = {ProviderStatus.HEALTHY: 0, ProviderStatus.DEGRADED: 1, ProviderStatus.OFFLINE: 2}
        return sorted(pool, key=lambda p: (rank.get(p.status, 3), p.metadata.priority, p.id))

    def filter_by_capability(
        self,
        providers: List[BaseProvider],
        capability: ProviderCapabilityKind,
    ) -> List[BaseProvider]:
        return [p for p in providers if p.supports(capability)]
