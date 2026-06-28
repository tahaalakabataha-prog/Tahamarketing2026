from dataclasses import dataclass
from typing import Any, Dict

from orchestrator.orchestrator import MarketingOrchestrator
from services.market_intelligence_service import MarketAnalyzeRequest, MarketAnalysisResponse


@dataclass(frozen=True)
class MarketWorkflowDefinition:
    workflow_name: str
    api_path: str
    operation: str


class MarketAnalysisWorkflow:
    def __init__(self, orchestrator: MarketingOrchestrator, workflow_name: str, api_path: str, operation: str):
        self.orchestrator = orchestrator
        self.definition = MarketWorkflowDefinition(workflow_name=workflow_name, api_path=api_path, operation=operation)

    def run(self, payload: MarketAnalyzeRequest | Dict[str, Any]) -> MarketAnalysisResponse:
        normalized = self._normalize_payload(payload)
        orchestrated = self.orchestrator.execute(
            api_path=self.definition.api_path,
            operation=self.definition.operation,
            payload=normalized.model_dump(),
        )
        return MarketAnalysisResponse(**orchestrated.get("primary_result", {}))

    def _normalize_payload(self, payload: MarketAnalyzeRequest | Dict[str, Any]) -> MarketAnalyzeRequest:
        if isinstance(payload, MarketAnalyzeRequest):
            return payload
        if hasattr(MarketAnalyzeRequest, "model_validate"):
            return MarketAnalyzeRequest.model_validate(payload)
        return MarketAnalyzeRequest(**payload)
