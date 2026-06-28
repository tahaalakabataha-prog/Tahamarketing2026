from typing import Dict, List

from .ai_provider import AIProvider
from .ai_request import AIRequest
from .ai_response import AIResponse
from .provider_registry import ProviderRegistry


class AIGateway:
    def __init__(self, registry: ProviderRegistry | None = None):
        self.registry = registry or ProviderRegistry()

    def register_provider(self, provider: AIProvider) -> None:
        self.registry.register(provider)

    def available_providers(self) -> List[str]:
        return [provider.metadata.provider_name for provider in self.registry.list_all()]

    def route(self, request: AIRequest) -> AIProvider:
        if request.preferred_provider:
            preferred = self.registry.get(request.preferred_provider)
            if preferred and preferred.supports(request.capability) and preferred.metadata.enabled:
                return preferred

        candidates = self.registry.providers_for_capability(request.capability)
        if not candidates:
            raise ValueError(f"No provider registered for capability '{request.capability.value}'")
        return candidates[0]

    def execute(self, request: AIRequest) -> AIResponse:
        provider = self.route(request)
        return provider.execute(request)

    def build_routing_plan(self, request: AIRequest) -> Dict[str, object]:
        candidates = self.registry.providers_for_capability(request.capability)
        return {
            "operation_name": request.operation_name,
            "capability": request.capability.value,
            "preferred_provider": request.preferred_provider,
            "candidate_providers": [provider.metadata.provider_name for provider in candidates],
            "selected_provider": candidates[0].metadata.provider_name if candidates else None,
        }
