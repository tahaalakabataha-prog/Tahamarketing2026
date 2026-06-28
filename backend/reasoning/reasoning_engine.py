from typing import Any, Dict, List

from ai.ai_gateway import AIGateway
from .confidence_engine import ConfidenceEngine
from .inference_engine import InferenceEngine
from .reasoning_models import EvidenceItem, ReasoningResult
from .recommendation_engine import RecommendationEngine


class ReasoningEngine:
    def __init__(self, ai_gateway: AIGateway | None = None):
        self.inference_engine = InferenceEngine()
        self.recommendation_engine = RecommendationEngine()
        self.confidence_engine = ConfidenceEngine()
        self.ai_gateway = ai_gateway or AIGateway()

    def reason_over_candidates(
        self,
        *,
        candidates: List[Dict[str, Any]],
        service_profiles: Dict[str, Dict[str, Any]],
        shared_knowledge: List[Dict[str, Any]],
        needs: List[str],
        sector_name: str,
        sector_profile: Dict[str, List[str]],
        base_confidence_score: float,
    ) -> ReasoningResult:
        candidate_assessments = self.inference_engine.build_candidate_assessments(
            candidates=candidates,
            service_profiles=service_profiles,
            shared_knowledge=shared_knowledge,
            needs=needs,
            sector_name=sector_name,
            sector_profile=sector_profile,
        )

        recommendation = self.recommendation_engine.build_recommendation(candidate_assessments)
        primary_evidence: List[EvidenceItem] = candidate_assessments[0].evidence if candidate_assessments else []
        confidence_score = self.confidence_engine.calculate(
            assessments=candidate_assessments,
            evidence=primary_evidence,
            base_score=base_confidence_score,
        )

        return ReasoningResult(
            proposed_decision=recommendation["proposed_decision"],
            decision_reason=recommendation["decision_reason"],
            evidence_used=primary_evidence,
            confidence_score=confidence_score,
            alternatives=recommendation["alternatives"],
            reasoning_trace=recommendation["reasoning_trace"],
            candidate_assessments=candidate_assessments,
        )
