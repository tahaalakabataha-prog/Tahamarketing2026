from typing import Any, Dict

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata
from services.growth_models import CampaignIntelligenceResponse, GrowthAlternative, GrowthEvidenceItem, GrowthRequest


class CampaignIntelligenceService(BaseIntelligenceService):
    plugin_key = "campaign"
    supported_operations = {"campaign.analyze": "analyze_campaign"}
    api_paths = ["/api/campaign/analyze"]
    routing_keywords = ["حملة", "campaign", "عرض", "launch", "promotion"]
    request_model = GrowthRequest
    response_model = CampaignIntelligenceResponse
    execution_order = 151

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="campaign_intelligence",
                domain="campaign",
                description="Campaign planning and activation capability.",
            ),
            config=ServiceConfiguration(
                requested_engines=["content", "market", "customer", "company"],
                max_sections=16,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()

    def analyze_campaign(self, payload: GrowthRequest) -> CampaignIntelligenceResponse:
        return self.execute_service_operation("analyze_campaign", lambda: self._build_campaign_response(payload, None))

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        payload = self._coerce_request_payload(context.payload)
        result = self.execute_service_operation("analyze_campaign", lambda: self._build_campaign_response(payload, context))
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

    def _build_campaign_response(self, payload: GrowthRequest, context: Any | None) -> CampaignIntelligenceResponse:
        intelligence_response = self.execute_query(
            objective=f"بناء حملة نمو بيعية لقطاع {payload.sector} تنطلق من: {payload.objective}",
            context=self.build_context(
                objective=payload.objective,
                customer_description=payload.customer_description,
                sector=payload.sector,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
                constraints=payload.constraints,
            ),
            requested_engines=["content", "market", "customer", "company"],
        )
        shared_knowledge = self.get_shared_knowledge(intelligence_response)
        recommendation_result = self.get_context_service_result(context, "recommendation") if context else {}
        market_result = self.get_context_service_result(context, "market") if context else {}
        customer_result = self.get_context_service_result(context, "customer") if context else {}
        campaign_goal = f"تحويل اهتمام قطاع {payload.sector} إلى فرص بيع عبر عرض قيمة واضح وخطوة تواصل مباشرة."
        campaign_angles = [
            f"زاوية المشكلة: {customer_result.get('pain_points', ['ضعف الظهور'])[0]}",
            f"زاوية الحل: {recommendation_result.get('recommended_services', ['حل متكامل'])[0]}",
            f"زاوية السوق: {market_result.get('recommended_decision', 'استثمار الفرص الأقرب')}.",
        ]
        channel_plan = [
            "إنستغرام: عرض بصري سريع للحل والنتيجة.",
            "فيسبوك: شرح أوضح للحل وقصص حالات الاستخدام.",
            "واتساب: متابعة مباشرة مع دعوة لاتخاذ خطوة محددة.",
        ]
        offer_strategy = [
            "حوّل الخدمة المنفردة إلى باقة مرتبطة بمشكلة العميل.",
            "اجعل الرسالة الأساسية تدور حول النتيجة لا حول المنتج فقط.",
            "استخدم أمثلة قطاعية مشابهة لرفع الثقة وتسريع القرار.",
        ]
        launch_sequence = [
            "ابدأ برسالة جذب توضّح المشكلة الأكثر حضورًا.",
            "اتبعها بمحتوى إثبات وبناء ثقة.",
            "اختم بعرض واضح ودعوة مباشرة للتواصل أو طلب عرض سعر.",
        ]
        candidates = [
            {"service_name": "حملة قطاعية موجهة", "priority": "High", "rationale": campaign_angles[0], "source_file": "knowledge/company/brand-voice.md"},
            {"service_name": "إطلاق تسلسلي للحملة", "priority": "High", "rationale": launch_sequence[0], "source_file": "knowledge/brains/content-brain.md"},
            {"service_name": "رسالة قائمة على القيمة", "priority": "Medium", "rationale": offer_strategy[0], "source_file": "knowledge/company/company-profile.md"},
        ]
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles={item["service_name"]: {"target_customers": [payload.sector], "body": item["rationale"], "cross_sell": [], "services_included": []} for item in candidates},
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, *payload.constraints],
            sector_name=payload.sector,
            sector_profile={"recommended_services": recommendation_result.get("recommended_services", [])},
            base_confidence_score=self.calculate_confidence_score(base_score=40.0, signals=[min(18.0, len(shared_knowledge) * 2.0), 14.0]),
        )
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "campaign_summary": f"الحملة المقترحة توحّد الرسالة والقناة والعرض لتوليد فرص بيع فعلية في قطاع {payload.sector}.",
                "campaign_goal": campaign_goal,
                "campaign_angles": campaign_angles,
                "channel_plan": channel_plan,
                "offer_strategy": offer_strategy,
                "launch_sequence": launch_sequence,
                "confidence_score": reasoning_result.confidence_score,
                "evidence": [GrowthEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [GrowthAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
            },
        )
        standardized.pop("_shared_knowledge", None)
        return CampaignIntelligenceResponse(**standardized)