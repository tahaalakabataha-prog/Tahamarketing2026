"""
BaseProvider — abstract root for all provider adapters.

Concrete adapters (real OpenAI / Gemini / Claude / OpenRouter / Local
integrations) subclass `BaseProvider` and implement `_execute()`. All the
common concerns (status transitions, timing, exception wrapping, cost
computation, health probing) live here.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Dict

from .contracts import (
    ProviderCapabilityKind,
    ProviderHealthReport,
    ProviderMetadata,
    ProviderRequest,
    ProviderResponse,
    ProviderStatus,
)


class BaseProvider(ABC):
    def __init__(self, metadata: ProviderMetadata) -> None:
        self._metadata = metadata
        self._status: ProviderStatus = metadata.availability
        self._consecutive_failures = 0
        self._total_calls = 0
        self._total_failures = 0

    # ── identity / metadata ──
    @property
    def metadata(self) -> ProviderMetadata:
        return self._metadata

    @property
    def id(self) -> str:
        return self._metadata.id

    @property
    def name(self) -> str:
        return self._metadata.provider

    @property
    def status(self) -> ProviderStatus:
        return self._status

    def set_status(self, status: ProviderStatus) -> None:
        self._status = status

    def supports(self, capability: ProviderCapabilityKind) -> bool:
        return capability in self._metadata.supported_capabilities

    # ── execution ──
    def execute(self, request: ProviderRequest) -> ProviderResponse:
        """
        Public entrypoint. Guarantees:
          · OFFLINE short-circuit → error response, no side effects
          · Latency measurement in ms
          · Exception → ERROR response with counters updated
          · Health degradation after consecutive failures
        """
        if self._status == ProviderStatus.OFFLINE:
            return ProviderResponse(
                request_id=request.request_id,
                provider_id=self.id,
                provider=self.name,
                capability=request.capability,
                status=ProviderStatus.OFFLINE,
                error=f"Provider {self.id} is offline.",
            )
        if not self.supports(request.capability):
            return ProviderResponse(
                request_id=request.request_id,
                provider_id=self.id,
                provider=self.name,
                capability=request.capability,
                status=ProviderStatus.DEGRADED,
                error=f"Provider {self.id} does not support capability {request.capability.value}.",
            )

        self._total_calls += 1
        start = time.perf_counter()
        try:
            raw = self._execute(request) or {}
        except Exception as error:  # noqa: BLE001
            latency_ms = (time.perf_counter() - start) * 1000.0
            self._register_failure()
            return ProviderResponse(
                request_id=request.request_id,
                provider_id=self.id,
                provider=self.name,
                model=request.model,
                capability=request.capability,
                status=ProviderStatus.DEGRADED,
                error=str(error),
                latency_ms=latency_ms,
            )
        latency_ms = (time.perf_counter() - start) * 1000.0

        input_tokens = int(raw.get("_input_tokens", 0) or 0)
        output_tokens = int(raw.get("_output_tokens", 0) or 0)
        cost = self._compute_cost(request, input_tokens, output_tokens, extra=raw)
        clean = {k: v for k, v in raw.items() if not k.startswith("_")}
        self._register_success()
        return ProviderResponse(
            request_id=request.request_id,
            provider_id=self.id,
            provider=self.name,
            model=request.model or (self._metadata.models[0] if self._metadata.models else None),
            capability=request.capability,
            status=ProviderStatus.HEALTHY,
            output=clean,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost=cost,
        )

    def health_check(self) -> ProviderHealthReport:
        start = time.perf_counter()
        try:
            probe = self._health_probe() or {}
            status_str = probe.get("status")
            status = ProviderStatus(status_str) if isinstance(status_str, str) else self._status
            message = probe.get("message", "ok")
        except Exception as error:  # noqa: BLE001
            status = ProviderStatus.OFFLINE
            message = str(error)
        success_rate = 1.0
        if self._total_calls > 0:
            success_rate = 1.0 - (self._total_failures / self._total_calls)
        return ProviderHealthReport(
            provider_id=self.id,
            provider=self.name,
            status=status,
            latency_ms=(time.perf_counter() - start) * 1000.0,
            success_rate=success_rate,
            consecutive_failures=self._consecutive_failures,
            message=message,
        )

    # ── extension points ──
    @abstractmethod
    def _execute(self, request: ProviderRequest) -> Dict[str, Any]:
        """Concrete adapters implement this. Return dict with domain output;
        keys starting with `_` are treated as control metadata."""

    def _health_probe(self) -> Dict[str, Any]:
        """Subclasses may override to hit a real /health endpoint."""
        return {"status": self._status.value, "message": "ok"}

    # ── helpers ──
    def _compute_cost(
        self,
        request: ProviderRequest,
        input_tokens: int,
        output_tokens: int,
        extra: Dict[str, Any],
    ) -> float:
        pricing = self._metadata.pricing
        if request.capability == ProviderCapabilityKind.LLM:
            cost = (input_tokens / 1000.0) * pricing.per_1k_input_tokens
            cost += (output_tokens / 1000.0) * pricing.per_1k_output_tokens
            return round(cost, 6)
        if request.capability == ProviderCapabilityKind.IMAGE:
            return round(pricing.per_image * int(extra.get("_image_count", 1)), 6)
        if request.capability == ProviderCapabilityKind.AUDIO:
            return round(pricing.per_minute_audio * float(extra.get("_audio_minutes", 0.0)), 6)
        return 0.0

    def _register_success(self) -> None:
        self._consecutive_failures = 0
        if self._status == ProviderStatus.DEGRADED:
            self._status = ProviderStatus.HEALTHY

    def _register_failure(self) -> None:
        self._total_failures += 1
        self._consecutive_failures += 1
        # Simple health degradation heuristic — the HealthManager can override.
        if self._consecutive_failures >= 3 and self._status == ProviderStatus.HEALTHY:
            self._status = ProviderStatus.DEGRADED
