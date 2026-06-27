from typing import Any, Dict, List

from pydantic import BaseModel, Field


class IntelligenceRequest(BaseModel):
    objective: str = Field(..., min_length=3)
    requested_engines: List[str] = Field(default_factory=list)
    context: Dict[str, Any] = Field(default_factory=dict)
    max_sections: int = Field(default=12, ge=3, le=30)


class KnowledgeSectionMatch(BaseModel):
    title: str
    source_file: str
    score: int
    excerpt: str


class EngineBundle(BaseModel):
    engine_id: str
    category: str
    title: str
    source_file: str
    dependencies: List[str]
    knowledge_files: List[str]
    routing_score: int
    routing_reason: List[str]
    matched_sections: List[KnowledgeSectionMatch]


class RoutingSummary(BaseModel):
    selected_engines: List[str]
    selected_knowledge_files: List[str]
    reasoning: List[str]


class IntelligenceResponse(BaseModel):
    request_id: str
    routing: RoutingSummary
    bundles: List[EngineBundle]
    shared_matches: List[KnowledgeSectionMatch]
