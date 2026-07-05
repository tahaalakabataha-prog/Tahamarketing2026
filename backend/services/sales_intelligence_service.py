from functools import lru_cache
from typing import Any, Dict

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerIntelligenceService
from services.growth_models import GrowthAlternative, GrowthEvidenceItem, GrowthRequest, SalesIntelligenceResponse
from services.market_intelligence_service import MarketAnalyzeRequest, MarketIntelligenceService
from services.recommendation_service import RecommendationRequest, RecommendationService


class SalesIntelligenceService(BaseIntelligenceService):
    plugin_key = "sales"
    supported_operations = {"sales.analyze": "analyze_sales"}
    api_paths = ["/api/sales/analyze"]
    routing_keywords = ["مبيعات", "صفقة", "pipeline", "إغلاق", "تحويل"]
    request_model = GrowthRequest
    response_model = SalesIntelligenceResponse
    execution_order = 150

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="sales_intelligence",
                domain="sales",
                description="Sales planning and conversion acceleration capability.",
            ),
            config=ServiceConfiguration(
                requested_engines=["sales", "customer", "market", "company"],
                max_sections=16,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()
        self.customer_service = CustomerIntelligenceService(core_engine)
        self.market_service = MarketIntelligenceService(core_engine)
        self.recommendation_service = RecommendationService(core_engine)

    def analyze_sales(self, payload: GrowthRequest) -> SalesIntelligenceResponse:
        return self.execute_service_operation("analyze_sales", lambda: self._build_sales_response(payload, None))

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        payload = self._coerce_request_payload(context.payload)
        result = self.execute_service_operation("analyze_sales", lambda: self._build_sales_response(payload, context))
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

    @lru_cache(maxsize=1)
    def _load_sales_brain(self) -> str:
        return self.knowledge_service.read_text("knowledge/brains/sales-brain.md")

    def _build_sales_response(self, payload: GrowthRequest, context: Any | None) -> SalesIntelligenceResponse:
        intelligence_response = self.execute_query(
            objective=f"بناء خطة مبيعات عملية لرفع المبيعات في قطاع {payload.sector} بناءً على: {payload.objective}",
            context=self.build_context(
                objective=payload.objective,
                customer_description=payload.customer_description,
                sector=payload.sector,
                business_size=payload.business_size,
                needs=payload.needs,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
                constraints=payload.constraints,
            ),
        )
        shared_knowledge = self.get_shared_knowledge(intelligence_response)
        customer_result = self.get_context_service_result(context, "customer") if context else None
        market_result = self.get_context_service_result(context, "market") if context else None
        recommendation_result = self.get_context_service_result(context, "recommendation") if context else None
        if not customer_result:
            customer_result = self.customer_service.analyze_customer(
                CustomerAnalyzeRequest(
                    customer_description=payload.customer_description,
                    sector=payload.sector,
                    business_size=payload.business_size or "غير محدد",
                    needs=payload.needs,
                )
            ).model_dump()
        if not market_result:
            market_result = self.market_service.analyze_market(
                MarketAnalyzeRequest(
                    objective=payload.objective,
                    sector=payload.sector,
                    focus_area=payload.focus_area,
                    business_context=payload.business_context,
                    current_offer=payload.current_offer,
                    constraints=payload.constraints,
                )
            ).model_dump()
        if not recommendation_result:
            recommendation_result = self.recommendation_service.generate_recommendations(
                RecommendationRequest(
                    objective=payload.objective,
                    customer_description=payload.customer_description,
                    sector=payload.sector,
                    business_size=payload.business_size,
                    needs=payload.needs,
                    business_context=payload.business_context,
                    current_offer=payload.current_offer,
                    constraints=payload.constraints,
                    focus_area=payload.focus_area,
                )
            ).model_dump()

        value_proposition = [
            f"ابدأ بعرض القيمة المرتبط بـ {customer_result.get('pain_points', ['احتياج العميل'])[0]}",
            f"قدّم {recommendation_result.get('recommended_services', ['حل متكامل'])[0]} كحل رئيسي بدل بيع خدمة منفردة.",
            f"اربط القرار البيعي بميزة سوقية مثل: {market_result.get('recommended_decision', 'تعزيز القيمة والتميّز')}",
        ]
        sales_playbook = [
            "ابدأ الاستكشاف بتحديد المشكلة والميزانية والموعد قبل تقديم العرض.",
            f"وجّه العرض نحو الشريحة الأعلى أولوية: {customer_result.get('customer_segment', payload.sector)}.",
            "قدّم عرضًا متدرجًا: أساسي، متكامل، أعلى قيمة.",
            "تابع بعد العرض برسالة قصيرة توضّح القيمة والخطوة التالية بوضوح.",
        ]
        objection_handling = [
            "اعتراض السعر: وضّح القيمة والجودة والنتيجة قبل مناقشة الخصم.",
            "اعتراض التردد: اسأل عن سبب التأجيل الحقيقي ثم اقترح خطوة صغيرة قابلة للتنفيذ.",
            "اعتراض المورد الحالي: أبرز الفارق في الالتزام والحل المتكامل دون مهاجمة المنافس.",
        ]
        pipeline_actions = [
            f"استهدف أولًا قطاع {payload.sector} برسالة بيع مرتبطة بالمشكلة الأكثر وضوحًا.",
            f"ابدأ بفرصة البيع الأعلى: {recommendation_result.get('recommended_services', ['حل متكامل'])[0]}.",
            f"نفّذ متابعة موجهة باستخدام القرار: {recommendation_result.get('recommended_decision', 'قرار نمو تشغيلي')}.",
        ]
        target_segments = [customer_result.get("customer_segment", payload.sector), payload.sector, payload.business_size or "غير محدد"]

        candidates = [
            {"service_name": "بيع حل متكامل", "priority": "High", "rationale": value_proposition[0], "source_file": "knowledge/brains/sales-brain.md"},
            {"service_name": "متابعة بيعية منظمة", "priority": "High", "rationale": pipeline_actions[0], "source_file": "knowledge/brains/sales-brain.md"},
            {"service_name": "معالجة الاعتراضات بالقيمة", "priority": "Medium", "rationale": objection_handling[0], "source_file": "knowledge/company/brand-voice.md"},
        ]
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles=self._build_reasoning_profiles(candidates),
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, *payload.needs, *payload.constraints],
            sector_name=payload.sector,
            sector_profile={"recommended_services": recommendation_result.get("recommended_services", [])},
            base_confidence_score=self.calculate_confidence_score(base_score=42.0, signals=[min(18.0, len(shared_knowledge) * 2.0), 15.0]),
        )
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "sales_summary": f"خطة المبيعات تركّز على تحويل احتياج {customer_result.get('customer_segment', payload.sector)} إلى صفقة عبر عرض قيمة واضح، متابعة منظمة، ورسالة تركز على النتيجة.",
                "target_segments": list(dict.fromkeys(target_segments)),
                "value_proposition": value_proposition,
                "sales_playbook": sales_playbook,
                "objection_handling": objection_handling,
                "pipeline_actions": pipeline_actions,
                "confidence_score": reasoning_result.confidence_score,
                "evidence": [GrowthEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [GrowthAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
            },
        )
        standardized.pop("_shared_knowledge", None)
        return SalesIntelligenceResponse(**standardized)

    def _build_reasoning_profiles(self, candidates):
        return {
            item["service_name"]: {
                "target_customers": ["السوق العام"],
                "body": f"{item['service_name']} {item['rationale']}",
                "cross_sell": [],
                "services_included": [],
            }
            for item in candidates
        }