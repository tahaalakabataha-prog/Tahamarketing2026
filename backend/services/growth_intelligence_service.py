from typing import Any, Dict

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata
from services.growth_models import GrowthAlternative, GrowthEvidenceItem, GrowthExecuteResponse, GrowthRequest


class GrowthIntelligenceService(BaseIntelligenceService):
    plugin_key = "growth"
    supported_operations = {"growth.execute": "execute_growth"}
    api_paths = ["/api/growth/execute"]
    routing_keywords = ["growth", "نمو", "رفع المبيعات", "campaign", "content", "sales"]
    request_model = GrowthRequest
    response_model = GrowthExecuteResponse
    execution_order = 160

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="growth_intelligence",
                domain="growth",
                description="Unified growth workflow that combines sales, campaign, and content intelligence.",
            ),
            config=ServiceConfiguration(
                requested_engines=["sales", "content", "market", "customer", "company"],
                max_sections=18,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()

    def execute_growth(self, payload: GrowthRequest) -> GrowthExecuteResponse:
        raise ValueError("Growth workflow يجب تشغيله عبر الـ orchestrator حتى يحصل على نتائج القدرات السابقة.")

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        payload = self._coerce_request_payload(context.payload)
        result = self.execute_service_operation("execute_growth", lambda: self._build_growth_response(payload, context))
        return {
            "service_key": self.plugin_key,
            "result": result.model_dump(),
            "shared_context": self.extract_shared_context(result.model_dump()),
            "service_metadata": {
                "service_name": self.metadata.service_name,
                "domain": self.metadata.domain,
                "description": self.metadata.description,
                "version": self.metadata.version,
                "execution_order": self.execution_order,
            },
        }

    def _build_growth_response(self, payload: GrowthRequest, context: Any) -> GrowthExecuteResponse:
        intelligence_response = self.execute_query(
            objective=f"بناء خطة نمو موحدة لرفع المبيعات لقطاع {payload.sector} بناءً على: {payload.objective}",
            context=self.build_context(
                objective=payload.objective,
                customer_description=payload.customer_description,
                sector=payload.sector,
                business_size=payload.business_size,
                needs=payload.needs,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
                constraints=payload.constraints,
                focus_area=payload.focus_area,
            ),
            requested_engines=["sales", "content", "market", "customer", "company"],
        )
        shared_knowledge = self.get_shared_knowledge(intelligence_response)
        recommendation_result = self.get_context_service_result(context, "recommendation") or {}
        sales_result = self.get_context_service_result(context, "sales") or {}
        campaign_result = self.get_context_service_result(context, "campaign") or {}
        content_result = self.get_context_service_result(context, "content") or {}
        unified_next_actions = list(
            dict.fromkeys(
                [
                    *(sales_result.get("pipeline_actions", [])[:2]),
                    *(campaign_result.get("launch_sequence", [])[:2]),
                    *(content_result.get("content_plan", [])[:2]),
                    *(recommendation_result.get("recommended_next_actions", [])[:2]),
                ]
            )
        )[:6]
        north_star_goal = f"رفع المبيعات عبر تحويل قطاع {payload.sector} إلى تدفق منظم من الرسالة إلى الحملة إلى الفرصة البيعية."
        growth_decision = recommendation_result.get("recommended_decision", "بناء خطة نمو موحدة تبدأ بالعرض المتكامل ثم الحملة ثم المتابعة البيعية")
        candidates = [
            {"service_name": "توحيد مسار النمو", "priority": "High", "rationale": sales_result.get("sales_playbook", [north_star_goal])[0], "source_file": "knowledge/brains/sales-brain.md"},
            {"service_name": "إطلاق حملة مبيعات ومحتوى", "priority": "High", "rationale": campaign_result.get("campaign_goal", north_star_goal), "source_file": "knowledge/brains/content-brain.md"},
            {"service_name": "ترجمة الرسالة إلى طلبات فعلية", "priority": "Medium", "rationale": content_result.get("call_to_action_plan", ["دعوة إجراء واضحة"])[0], "source_file": "knowledge/company/brand-voice.md"},
        ]
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles={item["service_name"]: {"target_customers": [payload.sector], "body": item["rationale"], "cross_sell": [], "services_included": []} for item in candidates},
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, *payload.needs, *payload.constraints],
            sector_name=payload.sector,
            sector_profile={"recommended_services": recommendation_result.get("recommended_services", [])},
            base_confidence_score=self.calculate_confidence_score(base_score=45.0, signals=[min(20.0, len(shared_knowledge) * 2.0), 18.0]),
        )
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "growth_summary": "Growth Module يدمج العميل والسوق والتوصية مع المبيعات والحملات والمحتوى في مسار تنفيذي واحد لرفع المبيعات.",
                "north_star_goal": north_star_goal,
                "growth_decision": growth_decision,
                "priority_score": round((recommendation_result.get("priority_score", 0) + sales_result.get("confidence_score", 0) + campaign_result.get("confidence_score", 0) + content_result.get("confidence_score", 0)) / 4, 2),
                "confidence_score": reasoning_result.confidence_score,
                "sales": sales_result,
                "campaign": campaign_result,
                "content": content_result,
                "unified_next_actions": unified_next_actions,
                "evidence": [GrowthEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [GrowthAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
            },
        )
        standardized.pop("_shared_knowledge", None)
        return GrowthExecuteResponse(**standardized)