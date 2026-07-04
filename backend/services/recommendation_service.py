from functools import lru_cache
from typing import Any, Dict, List

from business_process.process_response_models import BusinessProcessSummary
from pydantic import BaseModel, Field

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerIntelligenceService
from services.market_intelligence_service import MarketAnalyzeRequest, MarketIntelligenceService


class RecommendationRequest(BaseModel):
    objective: str = Field(..., min_length=3)
    customer_description: str = Field(..., min_length=3)
    sector: str = Field(..., min_length=2)
    business_size: str = Field(default="")
    needs: List[str] = Field(default_factory=list)
    business_context: str = Field(default="")
    current_offer: str = Field(default="")
    constraints: List[str] = Field(default_factory=list)
    focus_area: str = Field(default="generate")


class RecommendationEvidenceItem(BaseModel):
    source_file: str
    title: str
    excerpt: str
    evidence_type: str
    weight: float


class RecommendationAlternative(BaseModel):
    label: str
    score: float
    reason: str


class RecommendationResponse(BaseModel):
    recommendation_type: str
    recommended_services: List[str]
    recommended_campaign: List[str]
    recommended_pricing_strategy: List[str]
    recommended_communication_style: List[str]
    recommended_next_actions: List[str]
    priority_score: float
    confidence_score: float
    evidence: List[RecommendationEvidenceItem] = Field(default_factory=list)
    alternatives: List[RecommendationAlternative] = Field(default_factory=list)
    customer_summary: str
    market_summary: str
    recommended_decision: str
    core_intelligence_request_id: str
    selected_engines: List[str]
    selected_knowledge_files: List[str]
    business_process: BusinessProcessSummary | None = None


class RecommendationService(BaseIntelligenceService):
    plugin_key = "recommendation"
    supported_operations = {
        "recommendations.generate": "generate_recommendations",
        "recommendations.services": "recommend_services",
        "recommendations.campaign": "recommend_campaign",
        "recommendations.pricing": "recommend_pricing",
        "recommendations.next_actions": "recommend_next_actions",
    }
    api_paths = [
        "/api/recommendations/generate",
        "/api/recommendations/services",
        "/api/recommendations/campaign",
        "/api/recommendations/pricing",
        "/api/recommendations/next-actions",
    ]
    routing_keywords = ["توصيه", "خدمه", "حمله", "تسعير", "خطوه", "قرار"]
    request_model = RecommendationRequest
    response_model = RecommendationResponse
    execution_order = 140

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="recommendation_intelligence",
                domain="recommendation",
                description="Unified operational recommendations across customer, market, and company knowledge.",
            ),
            config=ServiceConfiguration(
                requested_engines=["customer", "market", "company", "sales", "content"],
                max_sections=18,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()
        self.customer_service = CustomerIntelligenceService(core_engine)
        self.market_service = MarketIntelligenceService(core_engine)

    def generate_recommendations(self, payload: RecommendationRequest) -> RecommendationResponse:
        return self.execute_service_operation("generate_recommendations", lambda: self._build_recommendation_response(payload, "generate"))

    def recommend_services(self, payload: RecommendationRequest) -> RecommendationResponse:
        return self.execute_service_operation("recommend_services", lambda: self._build_recommendation_response(payload, "services"))

    def recommend_campaign(self, payload: RecommendationRequest) -> RecommendationResponse:
        return self.execute_service_operation("recommend_campaign", lambda: self._build_recommendation_response(payload, "campaign"))

    def recommend_pricing(self, payload: RecommendationRequest) -> RecommendationResponse:
        return self.execute_service_operation("recommend_pricing", lambda: self._build_recommendation_response(payload, "pricing"))

    def recommend_next_actions(self, payload: RecommendationRequest) -> RecommendationResponse:
        return self.execute_service_operation("recommend_next_actions", lambda: self._build_recommendation_response(payload, "next_actions"))

    def _build_recommendation_response(self, payload: RecommendationRequest, recommendation_type: str) -> RecommendationResponse:
        intelligence_response = self.execute_query(
            objective=self._build_objective(payload, recommendation_type),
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
        )
        shared_knowledge = self.get_shared_knowledge(intelligence_response)

        customer_result = self.customer_service.analyze_customer(
            CustomerAnalyzeRequest(
                customer_description=payload.customer_description,
                sector=payload.sector,
                business_size=payload.business_size or "غير محدد",
                needs=payload.needs,
            )
        )
        market_result = self.market_service.analyze_market(
            MarketAnalyzeRequest(
                objective=payload.objective,
                sector=payload.sector,
                focus_area=payload.focus_area,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
                constraints=payload.constraints,
            )
        )
        company_profile = self._load_company_profile()
        communication_style = self._build_communication_style(payload, customer_result, company_profile)
        recommended_services = self._build_recommended_services(customer_result, market_result, recommendation_type)
        recommended_campaign = self._build_recommended_campaign(payload, customer_result, market_result, company_profile)
        recommended_pricing_strategy = self._build_pricing_strategy(payload, market_result, company_profile)
        recommended_next_actions = self._build_next_actions(customer_result, market_result, recommendation_type)

        candidates = self._build_candidates(
            recommendation_type=recommendation_type,
            recommended_services=recommended_services,
            recommended_campaign=recommended_campaign,
            recommended_pricing_strategy=recommended_pricing_strategy,
            recommended_next_actions=recommended_next_actions,
        )
        base_confidence = self.calculate_confidence_score(
            base_score=40.0,
            signals=[
                min(20.0, customer_result.confidence_score / 5.0),
                min(20.0, market_result.confidence_score / 5.0),
                min(20.0, len(shared_knowledge) * 2.0),
            ],
        )
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles=self._build_reasoning_profiles(candidates),
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, payload.business_context, payload.current_offer, *payload.needs, *payload.constraints],
            sector_name=payload.sector,
            sector_profile={"recommended_services": [item["service_name"] for item in candidates[:3]]},
            base_confidence_score=base_confidence,
        )

        priority_score = self._calculate_priority_score(customer_result, market_result, recommendation_type)
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "recommendation_type": recommendation_type,
                "recommended_services": recommended_services,
                "recommended_campaign": recommended_campaign,
                "recommended_pricing_strategy": recommended_pricing_strategy,
                "recommended_communication_style": communication_style,
                "recommended_next_actions": recommended_next_actions,
                "priority_score": priority_score,
                "confidence_score": reasoning_result.confidence_score,
                "evidence": [RecommendationEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [RecommendationAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
                "customer_summary": customer_result.customer_profile.summary,
                "market_summary": market_result.market_summary,
                "recommended_decision": reasoning_result.proposed_decision,
            },
        )
        standardized.pop("_shared_knowledge", None)
        return RecommendationResponse(**standardized)

    def _build_objective(self, payload: RecommendationRequest, recommendation_type: str) -> str:
        mapping = {
            "generate": "إنشاء توصية تشغيلية موحدة تجمع العميل والسوق والشركة",
            "services": "اختيار أفضل الخدمات الموصى بها لهذا العميل",
            "campaign": "اقتراح حملة مناسبة وفق السوق والعميل والهوية",
            "pricing": "اقتراح استراتيجية تسعير عملية ومنضبطة بالقيمة",
            "next_actions": "اقتراح الخطوات التنفيذية التالية ذات الأولوية",
        }
        return f"{mapping[recommendation_type]} لقطاع {payload.sector} بناءً على: {payload.objective}"

    @lru_cache(maxsize=1)
    def _load_company_profile(self) -> Dict[str, List[str] | str]:
        brand_voice = self.knowledge_service.read_text("knowledge/company/brand-voice.md")
        company_profile = self.knowledge_service.read_text("knowledge/company/company-profile.md")
        return {
            "preferred_words": self.extract_bullets_after_heading(brand_voice, "الكلمات التي نحب استخدامها"),
            "forbidden_words": self.extract_bullets_after_heading(brand_voice, "الكلمات التي نتجنبها"),
            "brand_personality": [
                "احترافية",
                "ودودة",
                "واضحة",
                "عملية",
                "موثوقة",
            ],
            "brand_voice_by_audience": self._extract_brand_tone_by_audience(brand_voice),
            "competitive_advantages": self.extract_bullets_after_heading(company_profile, "المميزات الحالية"),
            "positioning": self.extract_text_after_heading(company_profile, "Market Positioning"),
            "promise": self.extract_text_after_heading(company_profile, "الوعد الأساسي للعلامة التجارية"),
        }

    def _extract_brand_tone_by_audience(self, text: str) -> Dict[str, str]:
        tones: Dict[str, str] = {}
        sections = self.extract_numbered_sections("knowledge/company/brand-voice.md")
        for title, body in sections:
            if self.clean_numbered_title(title) != "نبرة التواصل حسب الجمهور":
                continue
            lines = [line.strip() for line in body.splitlines() if line.strip() and line.strip() != "---"]
            for index in range(0, len(lines) - 1, 2):
                tones[lines[index]] = lines[index + 1]
        return tones

    def _build_recommended_services(
        self,
        customer_result,
        market_result,
        recommendation_type: str,
    ) -> List[str]:
        ordered = []
        for item in customer_result.recommended_services + customer_result.cross_sell + customer_result.upsell:
            if item not in ordered:
                ordered.append(item)
        decision_map = {
            "generate": market_result.recommended_decision,
            "services": market_result.recommended_decision,
            "campaign": "إدارة محتوى",
            "pricing": "بيع باقة متكاملة",
            "next_actions": customer_result.recommended_services[0] if customer_result.recommended_services else "حل مناسب",
        }
        market_hint = decision_map[recommendation_type]
        if market_hint and market_hint not in ordered:
            ordered.insert(0, market_hint)
        return ordered[:6]

    def _build_recommended_campaign(self, payload: RecommendationRequest, customer_result, market_result, company_profile: Dict[str, Any]) -> List[str]:
        campaign = [
            f"حملة تركّز على {customer_result.customer_profile.buying_motivations[0] if customer_result.customer_profile.buying_motivations else 'القيمة العملية'} لهذا القطاع.",
            f"رسالة أساسية: {market_result.recommended_decision}.",
            f"زاوية المحتوى: إبراز {company_profile['competitive_advantages'][0] if company_profile['competitive_advantages'] else 'الجودة والالتزام'}.",
        ]
        if payload.sector:
            campaign.append(f"خصّص أمثلة ومشاريع لحالة استخدام قطاع {payload.sector} بدل الخطاب العام.")
        return campaign[:5]

    def _build_pricing_strategy(self, payload: RecommendationRequest, market_result, company_profile: Dict[str, Any]) -> List[str]:
        strategy = list(market_result.pricing_recommendations[:4])
        strategy.append(f"ثبّت الرسالة السعرية حول: {company_profile['promise'] or 'قيمة حقيقية مقابل المال'}." )
        if payload.current_offer:
            strategy.append(f"قدّم {payload.current_offer} كحل متكامل لا كخدمات مفككة عند مناقشة السعر.")
        return list(dict.fromkeys(strategy))[:6]

    def _build_communication_style(self, payload: RecommendationRequest, customer_result, company_profile: Dict[str, Any]) -> List[str]:
        tones = company_profile.get("brand_voice_by_audience", {})
        sector_tone = tones.get(payload.sector, tones.get(customer_result.customer_profile.sector, "واضحة وعملية"))
        return [
            f"النبرة الأنسب: {sector_tone}.",
            f"استخدم كلمات مثل: {', '.join(company_profile['preferred_words'][:4])}.",
            "تجنب الضغط على العميل أو المبالغة في الوعود.",
            "اربط الرسالة بالمشكلة والحل والقيمة ثم دعوة واضحة للتواصل.",
        ]

    def _build_next_actions(self, customer_result, market_result, recommendation_type: str) -> List[str]:
        actions = []
        actions.extend(customer_result.customer_action_plan[:2])
        actions.extend(market_result.recommended_next_action[:2])
        if recommendation_type == "campaign":
            actions.append("ابدأ بإعداد محتوى أو مادة عرض تربط الفرصة السوقية مباشرة بحل الشركة.")
        if recommendation_type == "pricing":
            actions.append("هيّئ عرضًا سعريًا ببديل أساسي وبديل أعلى قيمة دون خصم عشوائي.")
        return list(dict.fromkeys(actions))[:6]

    def _build_candidates(
        self,
        *,
        recommendation_type: str,
        recommended_services: List[str],
        recommended_campaign: List[str],
        recommended_pricing_strategy: List[str],
        recommended_next_actions: List[str],
    ) -> List[Dict[str, str]]:
        mapping = {
            "generate": [
                {"service_name": recommended_services[0] if recommended_services else "حل متكامل", "priority": "High", "rationale": recommended_next_actions[0] if recommended_next_actions else "البدء بالحركة الأعلى أثرًا", "source_file": "knowledge/services/services-catalog.md"},
                {"service_name": "إطلاق حملة موجهة", "priority": "High", "rationale": recommended_campaign[0] if recommended_campaign else "دعم التوصية بحملة مناسبة", "source_file": "knowledge/company/brand-voice.md"},
                {"service_name": "تثبيت استراتيجية التسعير", "priority": "Medium", "rationale": recommended_pricing_strategy[0] if recommended_pricing_strategy else "حماية القيمة المدركة", "source_file": "knowledge/company/pricing-policy.md"},
            ],
            "services": [
                {"service_name": item, "priority": "High" if idx == 0 else "Medium", "rationale": f"خدمة موصى بها في الترتيب رقم {idx+1}", "source_file": "knowledge/services/services-catalog.md"}
                for idx, item in enumerate(recommended_services[:3])
            ],
            "campaign": [
                {"service_name": "إطلاق حملة موجهة", "priority": "High", "rationale": recommended_campaign[0] if recommended_campaign else "بناء حملة موحدة", "source_file": "knowledge/company/brand-voice.md"},
                {"service_name": "مواءمة الرسالة مع السوق", "priority": "Medium", "rationale": recommended_campaign[1] if len(recommended_campaign) > 1 else "ربط الحملة بالطلب الفعلي", "source_file": "knowledge/brains/market-brain.md"},
                {"service_name": "إبراز الميزة التنافسية", "priority": "Medium", "rationale": recommended_campaign[2] if len(recommended_campaign) > 2 else "تقوية الإقناع", "source_file": "knowledge/company/company-profile.md"},
            ],
            "pricing": [
                {"service_name": "تسعير قائم على القيمة", "priority": "High", "rationale": recommended_pricing_strategy[0] if recommended_pricing_strategy else "قيمة قبل السعر", "source_file": "knowledge/company/pricing-policy.md"},
                {"service_name": "بيع باقة متكاملة", "priority": "High", "rationale": recommended_pricing_strategy[1] if len(recommended_pricing_strategy) > 1 else "رفع متوسط الصفقة", "source_file": "knowledge/company/pricing-policy.md"},
                {"service_name": "ضبط الرسالة السعرية", "priority": "Medium", "rationale": recommended_pricing_strategy[2] if len(recommended_pricing_strategy) > 2 else "توضيح القيمة", "source_file": "knowledge/company/brand-voice.md"},
            ],
            "next_actions": [
                {"service_name": "تنفيذ الخطوة الأولى", "priority": "High", "rationale": recommended_next_actions[0] if recommended_next_actions else "بدء التنفيذ", "source_file": "knowledge/brains/customer-brain.md"},
                {"service_name": "تعزيز الخطوة التجارية", "priority": "Medium", "rationale": recommended_next_actions[1] if len(recommended_next_actions) > 1 else "رفع احتمالية الإغلاق", "source_file": "knowledge/brains/sales-brain.md"},
                {"service_name": "تثبيت الزاوية السوقية", "priority": "Medium", "rationale": recommended_next_actions[2] if len(recommended_next_actions) > 2 else "الحفاظ على الاتساق السوقي", "source_file": "knowledge/brains/market-brain.md"},
            ],
        }
        return mapping[recommendation_type]

    def _build_reasoning_profiles(self, candidates: List[Dict[str, str]]) -> Dict[str, Dict[str, Any]]:
        profiles: Dict[str, Dict[str, Any]] = {}
        for item in candidates:
            profiles[item["service_name"]] = {
                "target_customers": ["السوق العام"],
                "body": f"{item['service_name']} {item['rationale']}",
                "cross_sell": [],
                "services_included": [],
            }
        return profiles

    def _calculate_priority_score(self, customer_result, market_result, recommendation_type: str) -> float:
        boost_map = {"generate": 10.0, "services": 8.0, "campaign": 7.0, "pricing": 9.0, "next_actions": 6.0}
        return round(
            min(
                100.0,
                (customer_result.confidence_score * 0.45)
                + (market_result.confidence_score * 0.45)
                + boost_map[recommendation_type],
            ),
            2,
        )
