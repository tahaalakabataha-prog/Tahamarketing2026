from dataclasses import dataclass
from typing import Any, Dict

from orchestrator.orchestrator import MarketingOrchestrator
from services.growth_models import GrowthExecuteResponse, GrowthRequest


@dataclass(frozen=True)
class GrowthWorkflowDefinition:
    workflow_name: str = "growth_workflow"
    api_path: str = "/api/growth/execute"
    operation: str = "growth.execute"


class GrowthWorkflow:
    def __init__(self, orchestrator: MarketingOrchestrator):
        self.orchestrator = orchestrator
        self.definition = GrowthWorkflowDefinition()

    def run(self, payload: GrowthRequest | Dict[str, Any]) -> GrowthExecuteResponse:
        normalized = self._normalize_payload(payload)
        orchestrated = self.orchestrator.execute(
            api_path=self.definition.api_path,
            operation=self.definition.operation,
            payload=normalized.model_dump(),
        )
        return GrowthExecuteResponse(**orchestrated.get("primary_result", {}))

    def _normalize_payload(self, payload: GrowthRequest | Dict[str, Any]) -> GrowthRequest:
        if isinstance(payload, GrowthRequest):
            return payload
        if hasattr(GrowthRequest, "model_validate"):
            return GrowthRequest.model_validate(payload)
        return GrowthRequest(**payload)