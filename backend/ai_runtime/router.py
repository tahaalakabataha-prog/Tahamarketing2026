"""
AI Runtime — Router, Model Selector, Provider Selector, Failover.

`AIRouter.route()` returns `RouteDecision(provider, model, chain)`:

  · Provider Selection = who to try first (respecting explicit
    `request.provider`, else config `default_provider`, else the first
    configured provider from `fallback_order`).
  · Model Selection = which model on that provider (respecting explicit
    `request.model`, else provider default).
  · Failover chain = the ordered list of `(provider, model)` pairs to try
    after the first — built from `fallback_order` intersected with the
    configured providers.

When strategy is "cost", the cheapest eligible model is preferred over
the default. When strategy is "latency", the router prefers models with
tier="fast".
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .config import get_settings
from .contracts import ChatRequest
from .cost_optimizer import CostOptimizer
from .models_catalog import get_spec
from .providers import BaseAIProvider


@dataclass(frozen=True)
class RouteDecision:
    provider: str
    model: str
    chain: List[tuple[str, str]]  # ordered fallback [(provider, model), ...]
    reason: str


class AIRouter:
    def __init__(
        self,
        *,
        providers: Dict[str, BaseAIProvider],
        cost_optimizer: Optional[CostOptimizer] = None,
    ):
        self._providers = dict(providers)
        self._optimizer = cost_optimizer or CostOptimizer()

    # ── availability ──
    def configured_providers(self) -> List[str]:
        return [pid for pid, provider in self._providers.items() if provider.is_configured]

    def _resolve_model(self, provider_id: str, requested_model: Optional[str]) -> str:
        if requested_model:
            return requested_model
        provider = self._providers.get(provider_id)
        if provider is None:
            return ""
        return provider.default_model()

    # ── primary decision ──
    def route(self, request: ChatRequest) -> RouteDecision:
        settings = get_settings()
        eligible = self.configured_providers()

        if not eligible:
            # Nothing is configured. Return the requested/default provider
            # so the resulting call fails cleanly with a helpful message.
            provider_id = request.provider or settings.default_provider
            model = self._resolve_model(provider_id, request.model)
            return RouteDecision(provider_id, model, [], "no configured providers")

        # 1. Explicit provider on the request wins.
        if request.provider and request.provider in self._providers:
            provider_id = request.provider
            model = self._resolve_model(provider_id, request.model)
            chain = self._build_chain(request, primary=provider_id, primary_model=model)
            return RouteDecision(provider_id, model, chain, "explicit provider on request")

        # 2. Cost-optimised path.
        if settings.strategy == "cost":
            estimate = self._optimizer.choose_cheapest(request, eligible)
            if estimate is not None:
                provider_id, model = estimate.provider, estimate.model
                chain = self._build_chain(request, primary=provider_id, primary_model=model)
                return RouteDecision(provider_id, model, chain, "cheapest eligible model")

        # 3. Latency-optimised path prefers tier=fast.
        if settings.strategy == "latency":
            for pid in eligible:
                model = self._providers[pid].default_model()
                spec = get_spec(pid, model)
                if spec and spec.tier == "fast":
                    chain = self._build_chain(request, primary=pid, primary_model=model)
                    return RouteDecision(pid, model, chain, "latency-optimised (fast tier)")

        # 4. Default priority path.
        provider_id = settings.default_provider if settings.default_provider in eligible else eligible[0]
        model = self._resolve_model(provider_id, request.model)
        chain = self._build_chain(request, primary=provider_id, primary_model=model)
        return RouteDecision(provider_id, model, chain, "priority order")

    def _build_chain(
        self,
        request: ChatRequest,
        *,
        primary: str,
        primary_model: str,
    ) -> List[tuple[str, str]]:
        """
        Build an ordered failover chain starting with (primary, primary_model),
        then walking the configured `fallback_order` (skipping unconfigured
        providers and the primary itself).
        """
        settings = get_settings()
        chain: List[tuple[str, str]] = [(primary, primary_model)]
        for pid in settings.fallback_order:
            if pid == primary:
                continue
            provider = self._providers.get(pid)
            if provider is None or not provider.is_configured:
                continue
            chain.append((pid, provider.default_model()))
        return chain
