from typing import Dict, List

from .ai_request import AIRequest
from .ai_response import AIResponse
from .provider_manager import ProviderManager
from .provider_models import ProviderSelectionResult


class AIGateway:
    def __init__(self, provider_manager: ProviderManager | None = None):
        self.provider_manager = provider_manager or ProviderManager()

    def available_providers(self) -> List[str]:
        return [provider.provider_id for provider in self.provider_manager.list_providers()]

    def route(self, request: AIRequest) -> ProviderSelectionResult:
        selection = self.provider_manager.select_provider(
            capability=request.capability,
            preferred_provider_id=request.preferred_provider,
        )
        if not selection.selected_provider_id:
            raise ValueError(f"No provider registered for capability '{request.capability.value}'")
        return selection

    def execute(self, request: AIRequest) -> AIResponse:
        selection = self.route(request)
        provider = self.provider_manager.get_provider(selection.selected_provider_id)
        return AIResponse(
            capability=request.capability,
            provider_name=provider.name,
            operation_name=request.operation_name,
            status="not_implemented",
            output_text=None,
            output_data={
                "provider_id": provider.provider_id,
                "provider_type": provider.type,
                "base_url": provider.base_url,
            },
            reasoning_trace=[selection.reason, "No external adapter is connected in this phase."],
            metadata=provider.metadata,
        )

    def build_routing_plan(self, request: AIRequest) -> Dict[str, object]:
        selection = self.provider_manager.select_provider(
            capability=request.capability,
            preferred_provider_id=request.preferred_provider,
        )
        return {
            "operation_name": request.operation_name,
            "capability": request.capability.value,
            "preferred_provider": request.preferred_provider,
            "candidate_providers": selection.candidate_provider_ids,
            "selected_provider": selection.selected_provider_id,
            "selection_reason": selection.reason,
        }
