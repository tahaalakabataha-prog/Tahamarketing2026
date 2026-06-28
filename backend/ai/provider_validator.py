from urllib.parse import urlparse

from .provider_models import ProviderRecord, ProviderUpsertRequest


class ProviderValidator:
    def validate_upsert(self, payload: ProviderUpsertRequest) -> None:
        errors = self.collect_errors(payload)
        if errors:
            raise ValueError("; ".join(errors))

    def collect_errors(self, payload: ProviderUpsertRequest) -> list[str]:
        errors: list[str] = []
        if payload.priority < 0:
            errors.append("Provider priority must be zero or positive")
        if not payload.supported_capabilities:
            errors.append("Provider must declare at least one supported capability")
        if payload.status not in {"inactive", "available", "unavailable", "disabled"}:
            errors.append("Provider status is not valid")
        if payload.base_url:
            parsed = urlparse(payload.base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                errors.append("Provider base_url must be a valid HTTP/HTTPS URL")
        return errors

    def validate_record(self, provider: ProviderRecord) -> None:
        self.validate_upsert(ProviderUpsertRequest(**provider.model_dump()))
