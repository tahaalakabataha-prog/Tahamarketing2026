"""
BaseCapability — the abstract root of the Capability class hierarchy.

Every Capability (LLM / Image / Vision / PDF / Audio / Embedding / Tool)
inherits directly or indirectly from `BaseCapability`. The Task Engine only
ever talks to methods declared here — everything provider-specific is
hidden below the `execute()` seam.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from .contracts import (
    CapabilityKind,
    CapabilityMetadata,
    CapabilityRequest,
    CapabilityResponse,
    CapabilityStatus,
    HealthCheckResult,
)


class BaseCapability(ABC):
    """
    Abstract base for every capability. Concrete capabilities implement
    `_run()` — everything else (metadata management, status transitions,
    timing, error wrapping) is handled here for consistency across kinds.
    """

    def __init__(self, metadata: CapabilityMetadata) -> None:
        self._metadata = metadata
        self._status: CapabilityStatus = CapabilityStatus.AVAILABLE

    # ── metadata / identity ──
    @property
    def metadata(self) -> CapabilityMetadata:
        return self._metadata

    @property
    def id(self) -> str:
        return self._metadata.id

    @property
    def kind(self) -> CapabilityKind:
        return self._metadata.kind

    @property
    def status(self) -> CapabilityStatus:
        return self._status

    def set_status(self, status: CapabilityStatus) -> None:
        self._status = status

    def disable(self) -> None:
        self._status = CapabilityStatus.DISABLED

    def enable(self) -> None:
        if self._status == CapabilityStatus.DISABLED:
            self._status = CapabilityStatus.AVAILABLE

    # ── execution ──
    def execute(self, request: CapabilityRequest) -> CapabilityResponse:
        """
        Public execution entrypoint. Wraps `_run()` with:
          · Status short-circuit (DISABLED / UNAVAILABLE returns immediately)
          · Latency measurement
          · Exception → ERROR response (never bubbles up to the engine)
        """
        if self._status in (CapabilityStatus.DISABLED, CapabilityStatus.UNAVAILABLE):
            return CapabilityResponse(
                request_id=request.request_id,
                capability_id=self.id,
                kind=self.kind,
                status=self._status,
                error=f"Capability {self.id} is {self._status.value}.",
            )

        start = time.perf_counter()
        try:
            output = self._run(request) or {}
        except Exception as error:  # noqa: BLE001 — capability failures must not bubble.
            latency_ms = (time.perf_counter() - start) * 1000.0
            return CapabilityResponse(
                request_id=request.request_id,
                capability_id=self.id,
                kind=self.kind,
                status=CapabilityStatus.ERROR,
                latency_ms=latency_ms,
                error=str(error),
            )
        latency_ms = (time.perf_counter() - start) * 1000.0

        confidence = float(output.get("_confidence", 0.0) or 0.0)
        cost = float(output.get("_cost", self._metadata.cost_estimation))
        # Strip internal control keys before returning to caller.
        clean = {k: v for k, v in output.items() if not k.startswith("_")}
        return CapabilityResponse(
            request_id=request.request_id,
            capability_id=self.id,
            kind=self.kind,
            status=CapabilityStatus.AVAILABLE,
            output=clean,
            latency_ms=latency_ms,
            cost=cost,
            confidence=confidence,
        )

    def health_check(self) -> HealthCheckResult:
        """Default health check — subclasses may override for deeper probes."""
        start = time.perf_counter()
        try:
            probe = self._health_probe()
            status = probe.get("status") if isinstance(probe, dict) else None
            resolved = CapabilityStatus(status) if isinstance(status, str) else self._status
        except Exception as error:  # noqa: BLE001
            return HealthCheckResult(
                capability_id=self.id,
                status=CapabilityStatus.ERROR,
                latency_ms=(time.perf_counter() - start) * 1000.0,
                message=str(error),
            )
        return HealthCheckResult(
            capability_id=self.id,
            status=resolved,
            latency_ms=(time.perf_counter() - start) * 1000.0,
            message="ok" if resolved == CapabilityStatus.AVAILABLE else resolved.value,
        )

    # ── extension points ──
    @abstractmethod
    def _run(self, request: CapabilityRequest) -> Dict[str, Any]:
        """
        Perform the actual work. Return a dict; keys prefixed with `_` are
        treated as control metadata (e.g. `_confidence`, `_cost`) and are
        stripped from `CapabilityResponse.output`.
        """

    def _health_probe(self) -> Optional[Dict[str, Any]]:
        """Subclasses may override to probe an external dependency."""
        return {"status": self._status.value}
