from abc import ABC, abstractmethod
from typing import Dict, List, Optional

from .provider_models import ProviderRecord


class ProviderStorage(ABC):
    @abstractmethod
    def save(self, provider: ProviderRecord) -> ProviderRecord:
        raise NotImplementedError

    @abstractmethod
    def get(self, provider_id: str) -> Optional[ProviderRecord]:
        raise NotImplementedError

    @abstractmethod
    def delete(self, provider_id: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_all(self) -> List[ProviderRecord]:
        raise NotImplementedError


class InMemoryProviderStorage(ProviderStorage):
    def __init__(self):
        self._providers: Dict[str, ProviderRecord] = {}

    def save(self, provider: ProviderRecord) -> ProviderRecord:
        self._providers[provider.provider_id] = provider
        return provider

    def get(self, provider_id: str) -> Optional[ProviderRecord]:
        return self._providers.get(provider_id)

    def delete(self, provider_id: str) -> None:
        self._providers.pop(provider_id, None)

    def list_all(self) -> List[ProviderRecord]:
        return list(self._providers.values())
