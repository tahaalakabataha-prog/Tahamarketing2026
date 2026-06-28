from pathlib import Path

from fastapi import FastAPI, HTTPException

from ai.ai_gateway import AIGateway
from ai.ai_request import AIRequest
from ai.provider_capabilities import AICapability
from ai.provider_manager import ProviderManager
from ai.provider_models import (
    ProviderConnectionTestRequest,
    ProviderConnectionTestResult,
    ProviderPriorityUpdateRequest,
    ProviderRecord,
    ProviderSelectionResult,
    ProviderUpsertRequest,
    ProviderValidationResult,
)
from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.models import IntelligenceRequest, IntelligenceResponse
from orchestrator.orchestrator import MarketingOrchestrator
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerAnalyzeResponse
from workflows.customer_acquisition_workflow import CustomerAcquisitionWorkflow


app = FastAPI(title="Taha Marketing Brain Core Intelligence API")
engine = CoreIntelligenceEngine(Path(__file__).resolve().parent.parent)
provider_manager = ProviderManager()
ai_gateway = AIGateway(provider_manager=provider_manager)
marketing_orchestrator = MarketingOrchestrator(engine)
customer_acquisition_workflow = CustomerAcquisitionWorkflow(marketing_orchestrator)


def _provider_http_exception(error: ValueError) -> HTTPException:
    message = str(error)
    status_code = 404 if "not found" in message.lower() else 400
    return HTTPException(status_code=status_code, detail=message)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "core-intelligence-engine"}


@app.get("/api/core-intelligence/catalog")
def catalog() -> dict:
    return engine.catalog()


@app.post("/api/core-intelligence/query", response_model=IntelligenceResponse)
def query_core_intelligence(payload: IntelligenceRequest) -> IntelligenceResponse:
    return engine.handle(payload)


@app.post("/api/customer/analyze", response_model=CustomerAnalyzeResponse)
def analyze_customer(payload: CustomerAnalyzeRequest) -> CustomerAnalyzeResponse:
    return customer_acquisition_workflow.run(payload)


@app.get("/api/ai/providers", response_model=list[ProviderRecord])
def list_ai_providers() -> list[ProviderRecord]:
    return provider_manager.list_providers()


@app.post("/api/ai/providers", response_model=ProviderRecord)
def add_ai_provider(payload: ProviderUpsertRequest) -> ProviderRecord:
    try:
        return provider_manager.add_provider(payload)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.put("/api/ai/providers/{provider_id}", response_model=ProviderRecord)
def update_ai_provider(provider_id: str, payload: ProviderUpsertRequest) -> ProviderRecord:
    try:
        return provider_manager.update_provider(provider_id, payload)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.delete("/api/ai/providers/{provider_id}")
def delete_ai_provider(provider_id: str) -> dict:
    try:
        provider_manager.delete_provider(provider_id)
        return {"deleted": True, "provider_id": provider_id}
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/enable", response_model=ProviderRecord)
def enable_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.enable_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/disable", response_model=ProviderRecord)
def disable_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.disable_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/priority", response_model=ProviderRecord)
def change_ai_provider_priority(provider_id: str, payload: ProviderPriorityUpdateRequest) -> ProviderRecord:
    try:
        return provider_manager.change_priority(provider_id, payload.priority)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/default", response_model=ProviderRecord)
def set_default_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.set_default_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/validate", response_model=ProviderValidationResult)
def validate_ai_provider(payload: ProviderUpsertRequest) -> ProviderValidationResult:
    result = provider_manager.validate_provider(payload)
    return ProviderValidationResult(**result)


@app.post("/api/ai/providers/test-connection", response_model=ProviderConnectionTestResult)
def test_ai_provider_connection(payload: ProviderConnectionTestRequest) -> ProviderConnectionTestResult:
    try:
        result = provider_manager.test_connection(
            provider_id=payload.provider_id,
            capability=payload.capability,
            operation_name=payload.operation_name,
        )
        return ProviderConnectionTestResult(**result)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.get("/api/ai/providers/select/{capability}", response_model=ProviderSelectionResult)
def select_ai_provider(capability: AICapability, preferred_provider_id: str | None = None) -> ProviderSelectionResult:
    return provider_manager.select_provider(capability=capability, preferred_provider_id=preferred_provider_id)


@app.get("/api/ai/providers/routing-plan/{capability}")
def ai_provider_routing_plan(capability: AICapability, preferred_provider_id: str | None = None) -> dict:
    return ai_gateway.build_routing_plan(
        AIRequest(
            capability=capability,
            operation_name="provider_routing_plan",
            preferred_provider=preferred_provider_id,
        )
    )
