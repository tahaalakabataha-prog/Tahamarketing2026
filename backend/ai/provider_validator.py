from .provider_models import ProviderRecord, ProviderUpsertRequest


class ProviderValidator:
    def validate_upsert(self, payload: ProviderUpsertRequest) -> None:
        if payload.priority < 0:
            raise ValueError("Provider priority must be zero or positive")
        if not payload.supported_capabilities:
            raise ValueError("Provider must declare at least one supported capability")
        if payload.status not in {"inactive", "available", "unavailable", "disabled"}:
            raise ValueError("Provider status is not valid")

    def validate_record(self, provider: ProviderRecord) -> None:
        self.validate_upsert(ProviderUpsertRequest(**provider.model_dump()))
