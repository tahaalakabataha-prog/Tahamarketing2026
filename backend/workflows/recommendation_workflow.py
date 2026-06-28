from dataclasses import dataclass
from typing import Any, Dict

from orchestrator.orchestrator import MarketingOrchestrator
from services.recommendation_service import RecommendationRequest, RecommendationResponse


@dataclass(frozen=True)
class RecommendationWorkflowDefinition:
    workflow_name: str
    api_path: str
    operation: str


class RecommendationWorkflow:
    def __init__(self, orchestrator: MarketingOrchestrator, workflow_name: str, api_path: str, operation: str):
        self.orchestrator = orchestrator
        self.definition = RecommendationWorkflowDefinition(workflow_name=workflow_name, api_path=api_path, operation=operation)

    def run(self, payload: RecommendationRequest | Dict[str, Any]) -> RecommendationResponse:
        normalized = self._normalize_payload(payload)
        orchestrated = self.orchestrator.execute(
            api_path=self.definition.api_path,
            operation=self.definition.operation,
            payload=normalized.model_dump(),
        )
        return RecommendationResponse(**orchestrated.get("primary_result", {}))

    def _normalize_payload(self, payload: RecommendationRequest | Dict[str, Any]) -> RecommendationRequest:
        if isinstance(payload, RecommendationRequest):
            return payload
        if hasattr(RecommendationRequest, "model_validate"):
            return RecommendationRequest.model_validate(payload)
        return RecommendationRequest(**payload)
