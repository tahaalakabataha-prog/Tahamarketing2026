from functools import lru_cache
from typing import Any, Dict, List

from business_process.process_response_models import BusinessProcessSummary
from pydantic import BaseModel, Field

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata


class MarketAnalyzeRequest(BaseModel):
    objective: str = Field(..., min_length=3)
    sector: str = Field(default="")
    focus_area: str = Field(default="market")
    business_context: str = Field(default="")
    current_offer: str = Field(default="")
    constraints: List[str] = Field(default_factory=list)


class MarketEvidenceItem(BaseModel):
    source_file: str
    title: str
    excerpt: str
    evidence_type: str
    weight: float


class MarketAlternative(BaseModel):
    label: str
    score: float
    reason: str


class MarketDecision(BaseModel):
    decision: str
    reason: str
    evidence: List[MarketEvidenceItem] = Field(default_factory=list)
    confidence_score: float
    alternatives: List[MarketAlternative] = Field(default_factory=list)


class MarketAnalysisResponse(BaseModel):
    analysis_type: str
    market_summary: str
    competitor_analysis: List[str]
    opportunities: List[str]
    threats: List[str]
    seasonality_insights: List[str]
    pricing_recommendations: List[str]
    recommended_decision: str
    recommended_next_action: List[str]
    confidence_score: float
    evidence_used: List[MarketEvidenceItem] = Field(default_factory=list)
    alternatives: List[MarketAlternative] = Field(default_factory=list)
    core_intelligence_request_id: str
    selected_engines: List[str]
    selected_knowledge_files: List[str]
    business_process: BusinessProcessSummary | None = None


class MarketIntelligenceService(BaseIntelligenceService):
    plugin_key = "market"
    supported_operations = {
        "market.analyze": "analyze_market",
        "market.opportunities": "analyze_opportunities",
        "market.competitors": "analyze_competitors",
        "market.seasonality": "analyze_seasonality",
        "market.pricing": "analyze_pricing",
    }
    api_paths = [
        "/api/market/analyze",
        "/api/market/opportunities",
        "/api/market/competitors",
        "/api/market/seasonality",
        "/api/market/pricing",
    ]
    routing_keywords = ["سوق", "منافس", "منافسين", "فرصة", "موسم", "تسعير", "تهديد"]
    request_model = MarketAnalyzeRequest
    response_model = MarketAnalysisResponse
    execution_order = 120

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="market_intelligence",
                domain="market",
                description="Market analysis, competitors, opportunities, seasonality, and pricing recommendations.",
            ),
            config=ServiceConfiguration(
                requested_engines=["market", "customer", "company", "sales"],
                max_sections=16,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()

    def analyze_market(self, payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
        return self.execute_service_operation("analyze_market", lambda: self._build_market_response(payload, "market"))

    def analyze_opportunities(self, payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
        return self.execute_service_operation("analyze_opportunities", lambda: self._build_market_response(payload, "opportunities"))

    def analyze_competitors(self, payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
        return self.execute_service_operation("analyze_competitors", lambda: self._build_market_response(payload, "competitors"))

    def analyze_seasonality(self, payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
        return self.execute_service_operation("analyze_seasonality", lambda: self._build_market_response(payload, "seasonality"))

    def analyze_pricing(self, payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
        return self.execute_service_operation("analyze_pricing", lambda: self._build_market_response(payload, "pricing"))

    def _build_market_response(self, payload: MarketAnalyzeRequest, analysis_type: str) -> MarketAnalysisResponse:
        intelligence_response = self.execute_query(
            objective=self._build_objective(payload, analysis_type),
            context=self.build_context(
                objective=payload.objective,
                sector=payload.sector,
                focus_area=payload.focus_area,
                business_context=payload.business_context,
                current_offer=payload.current_offer,
                constraints=payload.constraints,
            ),
            requested_engines=self._requested_engines_for_analysis(analysis_type),
        )

        shared_knowledge = self.get_shared_knowledge(intelligence_response)
        market_profile = self._load_market_profile()
        pricing_policy = self._load_pricing_policy()

        competitor_analysis = self._build_competitor_analysis(shared_knowledge, market_profile, payload)
        opportunities = self._build_opportunities(shared_knowledge, market_profile, payload)
        threats = self._build_threats(shared_knowledge, market_profile, payload)
        seasonality_insights = self._build_seasonality(shared_knowledge, payload)
        pricing_recommendations = self._build_pricing_recommendations(pricing_policy, payload, competitor_analysis, opportunities)

        candidates = self._build_candidates(
            analysis_type=analysis_type,
            opportunities=opportunities,
            threats=threats,
            seasonality_insights=seasonality_insights,
            pricing_recommendations=pricing_recommendations,
            competitor_analysis=competitor_analysis,
        )
        base_confidence_score = self.calculate_confidence_score(
            base_score=35.0,
            signals=[min(25.0, len(shared_knowledge) * 3.0), min(20.0, len(opportunities) * 4.0), min(20.0, len(competitor_analysis) * 3.0)],
        )
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=candidates,
            service_profiles=self._build_reasoning_profiles(candidates),
            shared_knowledge=shared_knowledge,
            needs=[payload.objective, payload.business_context, payload.current_offer, *payload.constraints],
            sector_name=payload.sector or "السوق العام",
            sector_profile={"recommended_services": [item["service_name"] for item in candidates[:3]]},
            base_confidence_score=base_confidence_score,
        )

        summary = self._build_market_summary(payload, analysis_type, opportunities, threats, seasonality_insights, pricing_recommendations)
        next_actions = self._build_next_actions(analysis_type, reasoning_result.proposed_decision, opportunities, threats, pricing_recommendations)
        standardized = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "analysis_type": analysis_type,
                "market_summary": summary,
                "competitor_analysis": competitor_analysis,
                "opportunities": opportunities,
                "threats": threats,
                "seasonality_insights": seasonality_insights,
                "pricing_recommendations": pricing_recommendations,
                "recommended_decision": reasoning_result.proposed_decision,
                "recommended_next_action": next_actions,
                "confidence_score": reasoning_result.confidence_score,
                "evidence_used": [MarketEvidenceItem(**item.model_dump()) for item in reasoning_result.evidence_used],
                "alternatives": [MarketAlternative(**item.model_dump()) for item in reasoning_result.alternatives],
            },
        )
        standardized.pop("_shared_knowledge", None)
        return MarketAnalysisResponse(**standardized)

    def _build_objective(self, payload: MarketAnalyzeRequest, analysis_type: str) -> str:
        goals = {
            "market": "تحليل السوق وتحديد الفرص والتهديدات والقرار الأنسب",
            "opportunities": "اكتشاف الفرص السوقية القابلة للتنفيذ",
            "competitors": "تحليل المنافسين واستخراج أفضل رد استراتيجي",
            "seasonality": "تحليل الموسمية والمواسم المؤثرة على الطلب",
            "pricing": "تحليل التسعير وتقديم توصيات تسعير منضبطة بالقيمة",
        }
        return f"{goals[analysis_type]} لقطاع {payload.sector or 'عام'} ضمن السياق التالي: {payload.objective}"

    def _requested_engines_for_analysis(self, analysis_type: str) -> List[str]:
        mapping = {
            "market": ["market", "company", "customer"],
            "opportunities": ["market", "customer", "company"],
            "competitors": ["market", "company"],
            "seasonality": ["market", "content", "company"],
            "pricing": ["market", "sales", "company", "offer"],
        }
        return mapping[analysis_type]

    @lru_cache(maxsize=1)
    def _load_market_profile(self) -> Dict[str, List[str]]:
        competitors_text = self.knowledge_service.read_text("knowledge/market/competitors.md")
        seasons_text = self.knowledge_service.read_text("knowledge/market/seasons.md")
        return {
            "current_opportunities": self.extract_bullets_after_heading(competitors_text, "الفرص الحالية"),
            "future_opportunities": self.extract_bullets_after_heading(competitors_text, "الفرص المستقبلية"),
            "direct_threats": self.extract_bullets_after_heading(competitors_text, "التهديدات المباشرة"),
            "indirect_threats": self.extract_bullets_after_heading(competitors_text, "التهديدات غير المباشرة"),
            "competitive_advantages": self.extract_bullets_after_heading(competitors_text, "يجب التركيز دائماً على"),
            "main_seasons": [self.clean_numbered_title(title) for title, _ in self.extract_numbered_sections("knowledge/market/seasons.md")],
            "seasons_text": [seasons_text],
        }

    @lru_cache(maxsize=1)
    def _load_pricing_policy(self) -> Dict[str, List[str]]:
        text = self.knowledge_service.read_text("knowledge/company/pricing-policy.md")
        return {
            "pricing_rules": self.extract_bullets_after_heading(text, "قواعد التسعير"),
            "pricing_components": self.extract_bullets_after_heading(text, "الخامات")
            + self.extract_bullets_after_heading(text, "التشغيل")
            + self.extract_bullets_after_heading(text, "العمل البشري"),
            "discounts": self.extract_bullets_after_heading(text, "خصومات الكميات")
            + self.extract_bullets_after_heading(text, "خصومات العملاء الدائمين")
            + self.extract_bullets_after_heading(text, "الخصومات الموسمية"),
            "pricing_principles": self.extract_bullets_after_heading(text, "بل يشتري:"),
        }

    def _build_competitor_analysis(self, shared_knowledge: List[Dict[str, Any]], market_profile: Dict[str, List[str]], payload: MarketAnalyzeRequest) -> List[str]:
        insights = []
        for item in market_profile.get("competitive_advantages", [])[:3]:
            insights.append(f"ميزة تنافسية يجب إبرازها: {item}.")
        for match in shared_knowledge:
            text = self.normalize_arabic(match["excerpt"])
            if any(token in text for token in ["منافس", "اسعار", "جوده", "الخدمه"]):
                insights.append(match["excerpt"])
        if payload.sector:
            insights.append(f"في قطاع {payload.sector} يجب تجنب الحرب السعرية والتركيز على الجودة والالتزام.")
        return list(dict.fromkeys(insights))[:5]

    def _build_opportunities(self, shared_knowledge: List[Dict[str, Any]], market_profile: Dict[str, List[str]], payload: MarketAnalyzeRequest) -> List[str]:
        opportunities = list(market_profile.get("current_opportunities", [])) + list(market_profile.get("future_opportunities", []))
        if payload.sector:
            opportunities.insert(0, f"تخصيص عرض متكامل لقطاع {payload.sector} بدل بيع خدمة منفردة.")
        for match in shared_knowledge:
            text = self.normalize_arabic(match["excerpt"])
            if any(token in text for token in ["فرص", "موسم", "حملات", "قطاعات", "نمو"]):
                opportunities.append(match["excerpt"])
        return list(dict.fromkeys(opportunities))[:6]

    def _build_threats(self, shared_knowledge: List[Dict[str, Any]], market_profile: Dict[str, List[str]], payload: MarketAnalyzeRequest) -> List[str]:
        threats = list(market_profile.get("direct_threats", [])) + list(market_profile.get("indirect_threats", []))
        if payload.current_offer:
            threats.insert(0, f"أي تسعير غير منضبط للعرض الحالي ({payload.current_offer}) قد يضعف القيمة المدركة.")
        for match in shared_knowledge:
            text = self.normalize_arabic(match["excerpt"])
            if any(token in text for token in ["تهديد", "اسعار", "تكاليف", "انخفاض", "منافس"]):
                threats.append(match["excerpt"])
        return list(dict.fromkeys(threats))[:6]

    def _build_seasonality(self, shared_knowledge: List[Dict[str, Any]], payload: MarketAnalyzeRequest) -> List[str]:
        seasons_text = self.knowledge_service.read_text("knowledge/market/seasons.md")
        sections = self.extract_numbered_sections("knowledge/market/seasons.md")
        insights: List[str] = []
        for title, body in sections:
            clean_title = self.clean_numbered_title(title)
            if clean_title in {"التقويم التسويقي السنوي", "المواسم الرئيسية", "المواسم الدائمة", "قواعد التخطيط الموسمي"}:
                continue
            if payload.sector and self.normalize_arabic(payload.sector) in self.normalize_arabic(body):
                insights.append(f"موسم/محطة مؤثرة: {clean_title}.")
        if not insights:
            for token in ["رمضان", "العودة إلى المدارس", "افتتاح مشروع جديد", "موسم المعارض والفعاليات"]:
                if token in seasons_text:
                    insights.append(f"فرصة موسمية قابلة للتخطيط المبكر: {token}.")
        for match in shared_knowledge:
            if "موس" in self.normalize_arabic(match["excerpt"]):
                insights.append(match["excerpt"])
        return list(dict.fromkeys(insights))[:6]

    def _build_pricing_recommendations(
        self,
        pricing_policy: Dict[str, List[str]],
        payload: MarketAnalyzeRequest,
        competitor_analysis: List[str],
        opportunities: List[str],
    ) -> List[str]:
        recommendations = [
            "اعتمد التسعير القائم على القيمة وليس خفض السعر لمجرد المنافسة.",
            "اربط السعر بعناصر الجودة والالتزام وسرعة التنفيذ والراحة للعميل.",
        ]
        if payload.focus_area == "pricing" or payload.current_offer:
            recommendations.append("كوّن عرضًا سعريًا واضحًا يشرح الخامات والتشغيل والعمل البشري دون غموض.")
        if any("حرب" in item or "سعر" in item for item in competitor_analysis):
            recommendations.append("تجنب حرب الأسعار ووجّه الخطاب نحو القيمة طويلة الأمد والثقة.")
        if opportunities:
            recommendations.append("فضّل بيع الباقات والحلول المتكاملة لرفع القيمة المدركة ومتوسط الصفقة.")
        recommendations.extend([f"مرجع تسعيري داعم: {item}." for item in pricing_policy.get("pricing_principles", [])[:2]])
        return list(dict.fromkeys(recommendations))[:6]

    def _build_candidates(
        self,
        *,
        analysis_type: str,
        opportunities: List[str],
        threats: List[str],
        seasonality_insights: List[str],
        pricing_recommendations: List[str],
        competitor_analysis: List[str],
    ) -> List[Dict[str, str]]:
        candidates_map = {
            "market": [
                {"service_name": "توسيع التواجد في القطاعات الواعدة", "priority": "High", "rationale": opportunities[0] if opportunities else "فرصة نمو عامة", "source_file": "knowledge/market/competitors.md"},
                {"service_name": "تحصين الميزة التنافسية", "priority": "High", "rationale": competitor_analysis[0] if competitor_analysis else "تعزيز التفوق الحالي", "source_file": "knowledge/market/competitors.md"},
                {"service_name": "مراجعة التهديدات قبل التوسع", "priority": "Medium", "rationale": threats[0] if threats else "تقليل المخاطر قبل القرار", "source_file": "knowledge/market/competitors.md"},
            ],
            "opportunities": [
                {"service_name": "إطلاق عرض جديد موجّه", "priority": "High", "rationale": opportunities[0] if opportunities else "استثمار فرصة سوقية", "source_file": "knowledge/market/competitors.md"},
                {"service_name": "بناء باقة متكاملة للقطاع", "priority": "High", "rationale": opportunities[1] if len(opportunities) > 1 else "رفع القيمة التجارية", "source_file": "knowledge/services/services-catalog.md"},
                {"service_name": "اختبار قطاع فرعي واعد", "priority": "Medium", "rationale": opportunities[2] if len(opportunities) > 2 else "استكشاف قطاع جديد", "source_file": "knowledge/market/target-customers.md"},
            ],
            "competitors": [
                {"service_name": "تعزيز الجودة والمتابعة", "priority": "High", "rationale": competitor_analysis[0] if competitor_analysis else "تمييز تنافسي مباشر", "source_file": "knowledge/market/competitors.md"},
                {"service_name": "إعادة صياغة الرسالة السوقية", "priority": "Medium", "rationale": competitor_analysis[1] if len(competitor_analysis) > 1 else "مواجهة نقاط ضعف المنافس", "source_file": "knowledge/brains/market-brain.md"},
                {"service_name": "تجنب المنافسة السعرية", "priority": "High", "rationale": threats[0] if threats else "منع تآكل القيمة", "source_file": "knowledge/company/pricing-policy.md"},
            ],
            "seasonality": [
                {"service_name": "إطلاق حملة موسمية مبكرة", "priority": "High", "rationale": seasonality_insights[0] if seasonality_insights else "استعداد مبكر للموسم", "source_file": "knowledge/market/seasons.md"},
                {"service_name": "تجهيز باقة موسمية", "priority": "High", "rationale": seasonality_insights[1] if len(seasonality_insights) > 1 else "رفع الجاهزية البيعية", "source_file": "knowledge/company/pricing-policy.md"},
                {"service_name": "مواءمة المحتوى مع الموسم", "priority": "Medium", "rationale": seasonality_insights[2] if len(seasonality_insights) > 2 else "تحسين توقيت الرسائل", "source_file": "knowledge/brains/content-brain.md"},
            ],
            "pricing": [
                {"service_name": "تسعير قائم على القيمة", "priority": "High", "rationale": pricing_recommendations[0] if pricing_recommendations else "قيمة قبل السعر", "source_file": "knowledge/company/pricing-policy.md"},
                {"service_name": "بيع باقة متكاملة", "priority": "High", "rationale": pricing_recommendations[1] if len(pricing_recommendations) > 1 else "رفع متوسط الطلب", "source_file": "knowledge/company/pricing-policy.md"},
                {"service_name": "ضبط الخصومات ضمن السياسة", "priority": "Medium", "rationale": pricing_recommendations[2] if len(pricing_recommendations) > 2 else "منع الخصومات العشوائية", "source_file": "knowledge/company/pricing-policy.md"},
            ],
        }
        return candidates_map[analysis_type]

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

    def _build_market_summary(
        self,
        payload: MarketAnalyzeRequest,
        analysis_type: str,
        opportunities: List[str],
        threats: List[str],
        seasonality_insights: List[str],
        pricing_recommendations: List[str],
    ) -> str:
        return (
            f"تحليل {analysis_type} لقطاع {payload.sector or 'عام'} يشير إلى فرص مثل {', '.join(opportunities[:2]) if opportunities else 'فرص محدودة'}, "
            f"مع تهديدات مثل {', '.join(threats[:2]) if threats else 'مخاطر مسيطَر عليها'}، "
            f"وفرص موسمية/سعرية مرتبطة بـ {', '.join((seasonality_insights[:1] + pricing_recommendations[:1])) or ['الاستعداد المبكر والقيمة']}."
        )

    def _build_next_actions(
        self,
        analysis_type: str,
        proposed_decision: str,
        opportunities: List[str],
        threats: List[str],
        pricing_recommendations: List[str],
    ) -> List[str]:
        actions = [f"اعتمد القرار المقترح: {proposed_decision}."]
        if opportunities:
            actions.append(f"ابدأ بأعلى فرصة حالية: {opportunities[0]}.")
        if threats:
            actions.append(f"ضع إجراء احترازيًا ضد التهديد الأبرز: {threats[0]}.")
        if analysis_type == "pricing" and pricing_recommendations:
            actions.append(f"طبّق التوصية السعرية الأولى: {pricing_recommendations[0]}.")
        if analysis_type == "seasonality":
            actions.append("ابدأ إعداد العرض والمحتوى قبل الموسم بمدة كافية.")
        return actions[:5]
