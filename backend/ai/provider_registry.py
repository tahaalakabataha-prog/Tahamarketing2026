from typing import Dict, List, Optional

from .ai_provider import AIProvider
from .provider_capabilities import AICapability


class ProviderRegistry:
    def __init__(self):
        self._providers: Dict[str, AIProvider] = {}

    def register(self, provider: AIProvider) -> None:
        self._providers[provider.metadata.provider_name] = provider

    def unregister(self, provider_name: str) -> None:
        self._providers.pop(provider_name, None)

    def get(self, provider_name: str) -> Optional[AIProvider]:
        return self._providers.get(provider_name)

    def list_all(self) -> List[AIProvider]:
        return list(self._providers.values())

    def providers_for_capability(self, capability: AICapability) -> List[AIProvider]:
        providers = [provider for provider in self._providers.values() if provider.supports(capability) and provider.metadata.enabled]
        return sorted(providers, key=lambda item: item.metadata.priority)
