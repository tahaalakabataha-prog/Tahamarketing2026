from typing import Any, Dict, List

from .reasoning_models import CandidateAssessment, DecisionFactor, EvidenceItem


class InferenceEngine:
    def build_candidate_assessments(
        self,
        *,
        candidates: List[Dict[str, Any]],
        service_profiles: Dict[str, Dict[str, Any]],
        shared_knowledge: List[Dict[str, Any]],
        needs: List[str],
        sector_name: str,
        sector_profile: Dict[str, List[str]],
    ) -> List[CandidateAssessment]:
        assessments: List[CandidateAssessment] = []
        preferred_services = set(sector_profile.get("recommended_services", []))

        for candidate in candidates:
            service_name = candidate["service_name"]
            profile = service_profiles.get(service_name, {})
            factors: List[DecisionFactor] = []
            evidence = self._collect_evidence(service_name, shared_knowledge)

            if service_name in preferred_services:
                factors.append(
                    DecisionFactor(
                        factor_name="sector_preference",
                        score=22.0,
                        rationale="الخدمة موصى بها صراحةً لهذا القطاع في المعرفة المرجعية.",
                    )
                )

            target_customers = profile.get("target_customers", [])
            if sector_name in target_customers:
                factors.append(
                    DecisionFactor(
                        factor_name="sector_alignment",
                        score=18.0,
                        rationale="الخدمة تستهدف نفس الشريحة التشغيلية للعميل.",
                    )
                )

            need_matches = self._calculate_need_matches(profile, needs)
            if need_matches["score"] > 0:
                factors.append(
                    DecisionFactor(
                        factor_name="needs_coverage",
                        score=need_matches["score"],
                        rationale=need_matches["reason"],
                    )
                )

            if evidence:
                factors.append(
                    DecisionFactor(
                        factor_name="knowledge_evidence",
                        score=min(18.0, sum(item.weight for item in evidence)),
                        rationale="الخدمة مدعومة بأدلة مسترجعة من النواة المعرفية الحالية.",
                    )
                )

            if profile.get("cross_sell") or profile.get("services_included"):
                factors.append(
                    DecisionFactor(
                        factor_name="solution_depth",
                        score=8.0,
                        rationale="الخدمة قابلة للتوسيع إلى حل متكامل أو بيع إضافي.",
                    )
                )

            total_score = round(sum(factor.score for factor in factors), 2)
            assessments.append(
                CandidateAssessment(
                    candidate_id=service_name,
                    candidate_label=service_name,
                    factors=factors,
                    evidence=evidence,
                    total_score=total_score,
                )
            )

        assessments.sort(key=lambda item: (-item.total_score, item.candidate_label))
        return assessments

    def _calculate_need_matches(self, profile: Dict[str, Any], needs: List[str]) -> Dict[str, Any]:
        profile_text_parts = []
        for value in profile.values():
            if isinstance(value, list):
                profile_text_parts.extend(str(item) for item in value)
            elif isinstance(value, str):
                profile_text_parts.append(value)
        profile_text = self._normalize(" ".join(profile_text_parts))

        matched_needs = []
        for need in needs:
            normalized_need = self._normalize(need)
            if normalized_need and normalized_need in profile_text:
                matched_needs.append(need)

        return {
            "score": min(30.0, len(matched_needs) * 10.0),
            "reason": (
                f"الخدمة تغطي الاحتياجات التالية مباشرة: {', '.join(matched_needs)}."
                if matched_needs
                else ""
            ),
        }

    def _collect_evidence(self, service_name: str, shared_knowledge: List[Dict[str, Any]]) -> List[EvidenceItem]:
        service_token = self._normalize(service_name)
        evidence: List[EvidenceItem] = []

        for item in shared_knowledge:
            searchable_text = self._normalize(f"{item.get('title', '')} {item.get('excerpt', '')}")
            if service_token and service_token in searchable_text:
                evidence.append(
                    EvidenceItem(
                        source_file=item.get("source_file", ""),
                        title=item.get("title", ""),
                        excerpt=item.get("excerpt", ""),
                        evidence_type="direct-service-match",
                        weight=min(10.0, float(item.get("score", 0))),
                    )
                )

        return evidence[:4]

    def _normalize(self, text: str) -> str:
        return (
            text.lower()
            .replace("أ", "ا")
            .replace("إ", "ا")
            .replace("آ", "ا")
            .replace("ة", "ه")
            .replace("ى", "ي")
            .strip()
        )
