from typing import List, Optional

from .provider_capabilities import AICapability
from .provider_models import ProviderRecord, ProviderSelectionResult


class ProviderSelector:
    def select(
        self,
        *,
        providers: List[ProviderRecord],
        capability: AICapability,
        preferred_provider_id: Optional[str] = None,
    ) -> ProviderSelectionResult:
        candidates = [
            provider
            for provider in providers
            if provider.enabled and provider.status == "available" and capability in provider.supported_capabilities
        ]
        candidates.sort(key=lambda item: (0 if item.default_provider else 1, item.priority, item.name.lower()))

        if preferred_provider_id:
            preferred = next((provider for provider in candidates if provider.provider_id == preferred_provider_id), None)
            if preferred:
                return ProviderSelectionResult(
                    selected_provider_id=preferred.provider_id,
                    candidate_provider_ids=[provider.provider_id for provider in candidates],
                    capability=capability,
                    reason="Preferred provider is enabled, available, and supports the requested capability.",
                )

        if candidates:
            return ProviderSelectionResult(
                selected_provider_id=candidates[0].provider_id,
                candidate_provider_ids=[provider.provider_id for provider in candidates],
                capability=capability,
                reason="Selected by availability, default flag, and priority ordering.",
            )

        return ProviderSelectionResult(
            selected_provider_id=None,
            candidate_provider_ids=[],
            capability=capability,
            reason="No enabled and available provider supports the requested capability.",
        )
