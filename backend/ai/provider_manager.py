from typing import Dict, List, Optional

from .ai_request import AIRequest
from .provider_models import ProviderRecord, ProviderSelectionResult, ProviderUpsertRequest
from .provider_selector import ProviderSelector
from .provider_storage import InMemoryProviderStorage, ProviderStorage
from .provider_validator import ProviderValidator
from .provider_capabilities import AICapability


class ProviderManager:
    def __init__(
        self,
        storage: ProviderStorage | None = None,
        validator: ProviderValidator | None = None,
        selector: ProviderSelector | None = None,
    ):
        self.storage = storage or InMemoryProviderStorage()
        self.validator = validator or ProviderValidator()
        self.selector = selector or ProviderSelector()

    def add_provider(self, payload: ProviderUpsertRequest) -> ProviderRecord:
        if self.storage.get(payload.provider_id):
            raise ValueError(f"Provider '{payload.provider_id}' already exists")
        return self._save(payload)

    def update_provider(self, provider_id: str, payload: ProviderUpsertRequest) -> ProviderRecord:
        existing = self.storage.get(provider_id)
        if not existing:
            raise ValueError(f"Provider '{provider_id}' not found")
        normalized_payload = payload.model_copy(update={"provider_id": provider_id})
        return self._save(normalized_payload)

    def delete_provider(self, provider_id: str) -> None:
        if not self.storage.get(provider_id):
            raise ValueError(f"Provider '{provider_id}' not found")
        self.storage.delete(provider_id)

    def enable_provider(self, provider_id: str) -> ProviderRecord:
        return self._patch(provider_id, enabled=True, status="available")

    def disable_provider(self, provider_id: str) -> ProviderRecord:
        return self._patch(provider_id, enabled=False, status="disabled", default_provider=False)

    def change_priority(self, provider_id: str, priority: int) -> ProviderRecord:
        return self._patch(provider_id, priority=priority)

    def set_default_provider(self, provider_id: str) -> ProviderRecord:
        target = self.get_provider(provider_id)
        for provider in self.list_providers():
            if provider.default_provider and provider.provider_id != provider_id:
                self.storage.save(provider.model_copy(update={"default_provider": False}))
        updated = target.model_copy(update={"default_provider": True, "enabled": True})
        self.validator.validate_record(updated)
        return self.storage.save(updated)

    def get_provider(self, provider_id: str) -> ProviderRecord:
        provider = self.storage.get(provider_id)
        if not provider:
            raise ValueError(f"Provider '{provider_id}' not found")
        return provider

    def list_providers(self) -> List[ProviderRecord]:
        return sorted(self.storage.list_all(), key=lambda item: item.priority)

    def validate_provider(self, payload: ProviderUpsertRequest) -> Dict[str, object]:
        errors = self.validator.collect_errors(payload)
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "normalized_status": payload.status,
            "supported_capabilities": payload.supported_capabilities,
        }

    def select_provider(self, capability: AICapability, preferred_provider_id: Optional[str] = None) -> ProviderSelectionResult:
        return self.selector.select(
            providers=self.list_providers(),
            capability=capability,
            preferred_provider_id=preferred_provider_id,
        )

    def test_connection(self, provider_id: str, capability: AICapability, operation_name: str = "provider_connection_test") -> Dict[str, object]:
        provider = self.get_provider(provider_id)
        selection = self.select_provider(capability=capability, preferred_provider_id=provider_id)
        request = AIRequest(
            capability=capability,
            operation_name=operation_name,
            preferred_provider=provider_id,
        )
        routing_plan = {
            "operation_name": request.operation_name,
            "capability": request.capability.value,
            "preferred_provider": request.preferred_provider,
            "candidate_providers": selection.candidate_provider_ids,
            "selected_provider": selection.selected_provider_id,
            "selection_reason": selection.reason,
        }

        success = selection.selected_provider_id == provider_id and provider.enabled and provider.status == "available"
        message = (
            "Provider is configuration-ready and selectable by the AI gateway."
            if success
            else "Provider is stored, but it is not currently selectable by the AI gateway."
        )
        return {
            "provider_id": provider.provider_id,
            "provider_name": provider.name,
            "capability": capability,
            "success": success,
            "status": provider.status,
            "message": message,
            "routing_plan": routing_plan,
        }

    def _save(self, payload: ProviderUpsertRequest) -> ProviderRecord:
        self.validator.validate_upsert(payload)
        record = ProviderRecord(**payload.model_dump())
        if record.default_provider:
            for provider in self.list_providers():
                if provider.default_provider and provider.provider_id != record.provider_id:
                    self.storage.save(provider.model_copy(update={"default_provider": False}))
        self.validator.validate_record(record)
        return self.storage.save(record)

    def _patch(self, provider_id: str, **changes) -> ProviderRecord:
        current = self.get_provider(provider_id)
        updated = current.model_copy(update=changes)
        self.validator.validate_record(updated)
        return self.storage.save(updated)
