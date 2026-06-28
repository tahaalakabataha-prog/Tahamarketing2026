from typing import List

from .reasoning_models import CandidateAssessment, EvidenceItem


class ConfidenceEngine:
    def calculate(self, *, assessments: List[CandidateAssessment], evidence: List[EvidenceItem], base_score: float) -> float:
        if not assessments:
            return round(max(0.0, min(100.0, base_score)), 2)

        primary_score = assessments[0].total_score
        secondary_score = assessments[1].total_score if len(assessments) > 1 else 0.0
        score_gap = max(0.0, primary_score - secondary_score)
        evidence_strength = sum(item.weight for item in evidence[:5])

        confidence = base_score + min(20.0, primary_score / 4.0) + min(10.0, score_gap / 2.0) + min(15.0, evidence_strength)
        return round(max(0.0, min(100.0, confidence)), 2)
