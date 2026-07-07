"""
Provider Health Manager.

Aggregates health probes across the whole registry and exposes a single
report suitable for a dashboard / health endpoint. Kept independent of the
`BaseProvider` implementation.
"""
from __future__ import annotations

from typing import Dict, List

from .base import BaseProvider
from .contracts import AggregateHealthReport, ProviderHealthReport, ProviderStatus
from .registry import ProviderRegistry


class ProviderHealthManager:
    def __init__(self, registry: ProviderRegistry) -> None:
        self.registry = registry

    def check(self, provider: BaseProvider) -> ProviderHealthReport:
        return provider.health_check()

    def check_all(self) -> List[ProviderHealthReport]:
        return [self.check(p) for p in self.registry.list()]

    def aggregate(self) -> AggregateHealthReport:
        reports = self.check_all()
        counts: Dict[ProviderStatus, int] = {s: 0 for s in ProviderStatus}
        for report in reports:
            counts[report.status] = counts.get(report.status, 0) + 1
        return AggregateHealthReport(
            total=len(reports),
            healthy=counts.get(ProviderStatus.HEALTHY, 0),
            degraded=counts.get(ProviderStatus.DEGRADED, 0),
            offline=counts.get(ProviderStatus.OFFLINE, 0),
            reports=reports,
        )

    def mark_offline(self, provider_id: str) -> None:
        provider = self.registry.get(provider_id)
        if provider is not None:
            provider.set_status(ProviderStatus.OFFLINE)

    def mark_healthy(self, provider_id: str) -> None:
        provider = self.registry.get(provider_id)
        if provider is not None:
            provider.set_status(ProviderStatus.HEALTHY)
