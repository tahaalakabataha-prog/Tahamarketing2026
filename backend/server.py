from pathlib import Path

from fastapi import FastAPI

from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.models import IntelligenceRequest, IntelligenceResponse
from orchestrator.orchestrator import MarketingOrchestrator
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerAnalyzeResponse
from workflows.customer_acquisition_workflow import CustomerAcquisitionWorkflow


app = FastAPI(title="Taha Marketing Brain Core Intelligence API")
engine = CoreIntelligenceEngine(Path(__file__).resolve().parent.parent)
marketing_orchestrator = MarketingOrchestrator(engine)
customer_acquisition_workflow = CustomerAcquisitionWorkflow(marketing_orchestrator)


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
