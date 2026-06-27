from pathlib import Path

from fastapi import FastAPI

from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.models import IntelligenceRequest, IntelligenceResponse


app = FastAPI(title="Taha Marketing Brain Core Intelligence API")
engine = CoreIntelligenceEngine(Path(__file__).resolve().parent.parent)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "core-intelligence-engine"}


@app.get("/api/core-intelligence/catalog")
def catalog() -> dict:
    return engine.catalog()


@app.post("/api/core-intelligence/query", response_model=IntelligenceResponse)
def query_core_intelligence(payload: IntelligenceRequest) -> IntelligenceResponse:
    return engine.handle(payload)
