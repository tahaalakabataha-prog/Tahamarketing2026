"""
Provider Registry.

In-memory registry of Provider adapters. Never knows a concrete SDK.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from .base import BaseProvider
from .contracts import ProviderCapabilityKind, ProviderStatus


class ProviderRegistry:
    def __init__(self) -> None:
        self._by_id: Dict[str, BaseProvider] = {}

    # ── mutation ──
    def register(self, provider: BaseProvider) -> BaseProvider:
        if provider.id in self._by_id:
            raise ValueError(f"Provider '{provider.id}' is already registered.")
        self._by_id[provider.id] = provider
        return provider

    def replace(self, provider: BaseProvider) -> BaseProvider:
        self._by_id[provider.id] = provider
        return provider

    def unregister(self, provider_id: str) -> None:
        self._by_id.pop(provider_id, None)

    def register_many(self, providers: Iterable[BaseProvider]) -> None:
        for provider in providers:
            self.register(provider)

    def clear(self) -> None:
        self._by_id.clear()

    # ── query ──
    def has(self, provider_id: str) -> bool:
        return provider_id in self._by_id

    def get(self, provider_id: str) -> Optional[BaseProvider]:
        return self._by_id.get(provider_id)

    def require(self, provider_id: str) -> BaseProvider:
        provider = self._by_id.get(provider_id)
        if provider is None:
            raise KeyError(f"Provider '{provider_id}' is not registered.")
        return provider

    def list(self) -> List[BaseProvider]:
        return list(self._by_id.values())

    def by_name(self, name: str) -> List[BaseProvider]:
        return [p for p in self._by_id.values() if p.name == name]

    def by_capability(self, capability: ProviderCapabilityKind) -> List[BaseProvider]:
        return [p for p in self._by_id.values() if p.supports(capability)]

    def by_status(self, status: ProviderStatus) -> List[BaseProvider]:
        return [p for p in self._by_id.values() if p.status == status]

    def summary(self) -> Dict[str, int]:
        result: Dict[str, int] = {"total": len(self._by_id)}
        for provider in self._by_id.values():
            key = provider.status.value
            result[key] = result.get(key, 0) + 1
        return result
