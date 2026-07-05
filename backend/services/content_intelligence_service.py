from typing import Any, Dict

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata
from services.growth_models import ContentIntelligenceResponse, GrowthAlternative, GrowthEvidenceItem, GrowthRequest


class ContentIntelligenceService(BaseIntelligenceService):
    plugin_key = "content"
    supported_operations = {"content.analyze": "analyze_content"}
    api_paths = ["/api/content/analyze"]
    routing_keywords = ["محتوى", "content", "hook", "caption", "calendar"]
    request_model = GrowthRequest
    response_model = ContentIntelligenceResponse
    execution_order = 152

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="content_intelligence",
                domain="content",
                description="Content planning and message system capability.",
            ),
            config=ServiceConfiguration(
                requested_engines=["content", "customer", "market", "company"],
                max_sections=16,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()

    def analyze_content(self, payload: GrowthRequest) -> ContentIntelligenceResponse:
        return self.execute_service_operation("analyze_content", lambda: self._build_content_response(payload, None))

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        payload = self._coerce_request_payload(context.payload)
        result = self.execute_service_operation("analyze_content", lambda: self._build_content_response(payload, context))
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

    def _build_content_response(self, payload: GrowthRequest, context: Any | None) -> ContentIntelligenceResponse:
        intelligence_response = self.execute_query(
            objective=f"بناء نظام محتوى يدعم النمو والمبيعات لقطاع {payload.sector} انطلاقًا من: {payload.objective}",
            context=self.build_context(
                objective=payload.objective,
                customer_description=payload.customer_description,
                sector=payload.sector,
                needs=payload.needs,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
            ),
            requested_engines=["content", "customer", "market", "company"],
        )
        shared_knowledge = self.get_shared_knowledge(intelligence_response)
        recommendation_result = self.get_context_service_result(context, "recommendation") if context else {}
        customer_result = self.get_context_service_result(context, "customer") if context else {}
        messaging_pillars = [
            f"المشكلة الأساسية: {customer_result.get('pain_points', ['ضعف الظهور'])[0]}",
            f"الحل الرئيسي: {recommendation_result.get('recommended_services', ['حل متكامل'])[0]}",
            "الإثبات: جودة التنفيذ والالتزام والنتيجة.",
        ]
        hook_library = [
            f"إذا كنت تعمل في {payload.sector} فهذه أول نقطة يجب أن تراجعها قبل أي حملة.",
            "أكثر سبب يضعف ظهور المشروع ليس السعر بل غياب الرسالة الواضحة.",
            "قبل أن تنفق على أي إعلان، تأكد أن عرضك يشرح المشكلة والحل والقيمة.",
        ]
        content_plan = [
            "محتوى تعليمي يشرح المشكلة والسلوك الصحيح.",
            "محتوى ثقة يوضح مراحل التنفيذ أو مثالًا قريبًا من الواقع.",
            "محتوى بيعي يربط الحل بالنتيجة ويدعو للتواصل.",
        ]
        call_to_action_plan = [
            "اطلب استشارة سريعة لتحديد الخدمة الأنسب.",
            "أرسل تفاصيل نشاطك لنقترح باقة مناسبة.",
            "اطلب عرضًا يوضح القيمة والخطوات التالية بوضوح.",
        ]
        candidates = [
            {"service_name": "محتوى تعليمي جاذب", "priority": "High", "rationale": hook_library[0], "source_file": "knowledge/brains/content-brain.md"},
            {"service_name": "محتوى إثبات وثقة", "priority": "High", "rationale": content_plan[1], "source_file": "knowledge/company/company-profile.md"},
            {"service_name": "دعوة إجراء واضحة", "priority": "Medium", "rationale": call_to_action_plan[0], "source_file": "knowledge/company/brand-voice.md"},
        ]
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles={item["service_name"]: {"target_customers": [payload.sector], "body": item["rationale"], "cross_sell": [], "services_included": []} for item in candidates},
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, *payload.needs],
            sector_name=payload.sector,
            sector_profile={"recommended_services": recommendation_result.get("recommended_services", [])},
            base_confidence_score=self.calculate_confidence_score(base_score=41.0, signals=[min(18.0, len(shared_knowledge) * 2.0), 14.0]),
        )
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "content_summary": "نظام المحتوى المقترح يحوّل معرفة السوق والعميل إلى رسائل تعليمية وبيعية تولّد فرصًا حقيقية.",
                "messaging_pillars": messaging_pillars,
                "hook_library": hook_library,
                "content_plan": content_plan,
                "call_to_action_plan": call_to_action_plan,
                "confidence_score": reasoning_result.confidence_score,
                "evidence": [GrowthEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [GrowthAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
            },
        )
        standardized.pop("_shared_knowledge", None)
        return ContentIntelligenceResponse(**standardized)