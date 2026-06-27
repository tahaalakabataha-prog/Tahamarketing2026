from dataclasses import dataclass
from typing import Any, Dict

from orchestrator.orchestrator import MarketingOrchestrator
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerAnalyzeResponse


@dataclass(frozen=True)
class CustomerAcquisitionWorkflowDefinition:
    workflow_name: str = "customer_acquisition"
    api_path: str = "/api/customer/analyze"
    operation: str = "customer.analyze"
    description: str = "End-to-end workflow for analyzing a new customer acquisition opportunity."


class CustomerAcquisitionWorkflow:
    def __init__(self, orchestrator: MarketingOrchestrator):
        self.orchestrator = orchestrator
        self.definition = CustomerAcquisitionWorkflowDefinition()

    def run(self, payload: CustomerAnalyzeRequest | Dict[str, Any]) -> CustomerAnalyzeResponse:
        normalized_payload = self._normalize_payload(payload)
        orchestrated_result = self.orchestrator.execute(
            api_path=self.definition.api_path,
            operation=self.definition.operation,
            payload=normalized_payload.model_dump(),
        )
        primary_result = orchestrated_result.get("primary_result", {})
        return CustomerAnalyzeResponse(**primary_result)

    def _normalize_payload(self, payload: CustomerAnalyzeRequest | Dict[str, Any]) -> CustomerAnalyzeRequest:
        if isinstance(payload, CustomerAnalyzeRequest):
            return payload
        if hasattr(CustomerAnalyzeRequest, "model_validate"):
            return CustomerAnalyzeRequest.model_validate(payload)
        return CustomerAnalyzeRequest(**payload)
