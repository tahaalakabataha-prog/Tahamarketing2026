from typing import List

from .reasoning_models import CandidateAssessment, DecisionAlternative, ReasoningTraceStep


class RecommendationEngine:
    def build_recommendation(self, assessments: List[CandidateAssessment]) -> dict:
        if not assessments:
            return {
                "proposed_decision": "",
                "decision_reason": "لا توجد مرشحات كافية لاتخاذ قرار واضح.",
                "alternatives": [],
                "reasoning_trace": [
                    ReasoningTraceStep(step="candidate_selection", detail="لم يتم العثور على أي مرشح صالح.")
                ],
            }

        primary = assessments[0]
        top_factors = sorted(primary.factors, key=lambda item: -item.score)[:3]
        decision_reason = " ".join(factor.rationale for factor in top_factors if factor.rationale).strip()
        if not decision_reason:
            decision_reason = "تم اختيار هذا القرار لأنه صاحب أعلى توافق مع الأدلة والاحتياجات الحالية."

        alternatives = [
            DecisionAlternative(
                label=item.candidate_label,
                score=item.total_score,
                reason=(item.factors[0].rationale if item.factors else "بديل محتمل بدرجة ملاءمة أقل"),
            )
            for item in assessments[1:4]
        ]

        reasoning_trace = [
            ReasoningTraceStep(
                step="candidate_ranking",
                detail="تم ترتيب المرشحين وفق توافق القطاع والاحتياجات والأدلة المسترجعة.",
            ),
            ReasoningTraceStep(
                step="primary_decision",
                detail=f"تم اختيار {primary.candidate_label} كأفضل قرار أولي بدرجة {primary.total_score}.",
            ),
            ReasoningTraceStep(
                step="alternative_generation",
                detail=f"تم تجهيز {len(alternatives)} بدائل محتملة لدعم القرار.",
            ),
        ]

        return {
            "proposed_decision": primary.candidate_label,
            "decision_reason": decision_reason,
            "alternatives": alternatives,
            "reasoning_trace": reasoning_trace,
        }
