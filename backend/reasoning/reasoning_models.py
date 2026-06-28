from typing import List

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    source_file: str
    title: str
    excerpt: str
    evidence_type: str
    weight: float


class DecisionFactor(BaseModel):
    factor_name: str
    score: float
    rationale: str


class CandidateAssessment(BaseModel):
    candidate_id: str
    candidate_label: str
    factors: List[DecisionFactor] = Field(default_factory=list)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    total_score: float = 0.0


class DecisionAlternative(BaseModel):
    label: str
    score: float
    reason: str


class ReasoningTraceStep(BaseModel):
    step: str
    detail: str


class ReasoningResult(BaseModel):
    proposed_decision: str
    decision_reason: str
    evidence_used: List[EvidenceItem] = Field(default_factory=list)
    confidence_score: float
    alternatives: List[DecisionAlternative] = Field(default_factory=list)
    reasoning_trace: List[ReasoningTraceStep] = Field(default_factory=list)
    candidate_assessments: List[CandidateAssessment] = Field(default_factory=list)
