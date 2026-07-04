import re
from functools import lru_cache
from typing import Any, Dict, List, Tuple

from business_process.process_response_models import BusinessProcessSummary
from pydantic import BaseModel, Field

from reasoning.reasoning_engine import ReasoningEngine
from services.base_intelligence_service import BaseIntelligenceService, ServiceConfiguration, ServiceMetadata


SECTOR_ALIASES = {
    "الشركات": ["شركة", "شركات", "قطاع الشركات"],
    "المؤسسات": ["مؤسسة", "مؤسسات", "منظمة", "منظمات", "جمعية", "هيئة"],
    "المطاعم والكافيهات": ["مطعم", "مطاعم", "كافيه", "كوفي", "مقهى", "كافيهات"],
    "المدارس والجامعات": ["مدرسة", "مدارس", "جامعة", "جامعات", "مركز تعليمي"],
    "محلات الذهب والمجوهرات": ["ذهب", "مجوهرات", "محل ذهب", "ذهب ومجوهرات"],
    "متاجر الهدايا": ["هدايا", "متجر هدايا", "تغليف", "محل هدايا"],
    "الأفراد": ["فرد", "أفراد", "شخصي", "عميل فردي"],
}

LOW_PRIORITY_SECTORS = {"الأفراد", "متاجر الهدايا"}
HIGH_PRIORITY_SECTORS = {"الشركات", "المؤسسات"}


class CustomerAnalyzeRequest(BaseModel):
    customer_description: str = Field(..., min_length=3)
    sector: str = Field(..., min_length=2)
    business_size: str = Field(..., min_length=1)
    needs: List[str] = Field(default_factory=list)


class OpportunityItem(BaseModel):
    title: str
    opportunity_type: str
    priority: str
    rationale: str
    related_services: List[str]


class RecommendationItem(BaseModel):
    service_name: str
    priority: str
    rationale: str
    source_file: str


class CustomerProfile(BaseModel):
    customer_segment: str
    sector: str
    business_size: str
    summary: str
    needs: List[str]
    pain_points: List[str]
    buying_motivations: List[str]
    likely_objections: List[str]
    recommended_services: List[str]
    risk_level: str


class CustomerAnalyzeResponse(BaseModel):
    customer_segment: str
    pain_points: List[str]
    recommended_services: List[str]
    cross_sell: List[str]
    upsell: List[str]
    risk_level: str
    confidence_score: float
    opportunity_analysis: List[OpportunityItem]
    recommendation_engine: List[RecommendationItem]
    customer_profile: CustomerProfile
    customer_action_plan: List[str]
    core_intelligence_request_id: str
    selected_engines: List[str]
    selected_knowledge_files: List[str]
    business_process: BusinessProcessSummary | None = None


class CustomerIntelligenceService(BaseIntelligenceService):
    plugin_key = "customer"
    supported_operations = {"customer.analyze": "analyze_customer"}
    api_paths = ["/api/customer/analyze"]
    routing_keywords = ["عميل", "عملاء", "قطاع", "احتياج", "مبيعات"]
    request_model = CustomerAnalyzeRequest
    response_model = CustomerAnalyzeResponse
    execution_order = 100

    def __init__(self, core_engine):
        super().__init__(
            core_engine=core_engine,
            metadata=ServiceMetadata(
                service_name="customer_intelligence",
                domain="customer",
                description="Customer analysis, recommendation, opportunity mapping, and action planning.",
            ),
            config=ServiceConfiguration(
                requested_engines=["customer", "sales", "market", "company", "offer"],
                max_sections=14,
                include_shared_knowledge=True,
            ),
        )
        self.reasoning_engine = ReasoningEngine()

    def analyze_customer(self, payload: CustomerAnalyzeRequest) -> CustomerAnalyzeResponse:
        return self.execute_service_operation("analyze_customer", lambda: self._build_customer_bundle(payload)["response"])

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        payload = self._coerce_request_payload(context.payload)
        bundle = self.execute_service_operation("analyze_customer", lambda: self._build_customer_bundle(payload))
        response_payload = bundle["response"].model_dump() if hasattr(bundle["response"], "model_dump") else bundle["response"].dict()
        return {
            "service_key": self.plugin_key,
            "result": response_payload,
            "shared_context": {
                "shared_knowledge": bundle["shared_knowledge"],
                "selected_engines": response_payload.get("selected_engines", []),
                "selected_knowledge_files": response_payload.get("selected_knowledge_files", []),
                "confidence_scores": {self.plugin_key: response_payload.get("confidence_score", 0.0)},
            },
            "service_metadata": {
                "service_name": self.metadata.service_name,
                "domain": self.metadata.domain,
                "description": self.metadata.description,
                "version": self.metadata.version,
                "execution_order": self.execution_order,
            },
        }

    def _build_customer_bundle(self, payload: CustomerAnalyzeRequest) -> Dict[str, Any]:
        objective = (
            "تحليل عميل وتحديد الشريحة والاحتياجات والمشكلات والخدمات المناسبة "
            "وفرص البيع الإضافي والخطوة البيعية التالية "
            f"لعميل قطاعه {payload.sector} وحجم نشاطه {payload.business_size}."
        )
        intelligence_response = self.execute_query(
            objective=objective,
            context=self.build_context(
                customer_description=payload.customer_description,
                sector=payload.sector,
                business_size=payload.business_size,
                needs=payload.needs,
            ),
        )
        sector_name, sector_profile = self._resolve_sector_profile(payload.sector)
        service_profiles = self._load_service_profiles()
        offer_engine_data = self._load_offer_engine_data()
        shared_knowledge = self.get_shared_knowledge(intelligence_response)

        pain_points = self._analyze_customer_pain_points(payload, sector_profile, shared_knowledge)
        recommendations = self._recommend_services(
            payload=payload,
            sector_name=sector_name,
            sector_profile=sector_profile,
            service_profiles=service_profiles,
            shared_knowledge=shared_knowledge,
        )
        base_confidence_score = self._calculate_confidence_score(
            payload=payload,
            sector_profile=sector_profile,
            shared_knowledge=shared_knowledge,
            recommended_services=[item["service_name"] for item in recommendations[:5]],
        )
        reasoning_result = self.reasoning_engine.reason_over_candidates(
            candidates=recommendations[:5],
            service_profiles=service_profiles,
            shared_knowledge=shared_knowledge,
            needs=payload.needs,
            sector_name=sector_name,
            sector_profile=sector_profile,
            base_confidence_score=base_confidence_score,
        )
        recommended_services = self._build_reasoned_recommended_services(recommendations, reasoning_result)
        cross_sell = self._build_cross_sell(recommendations, service_profiles, sector_name)
        upsell = self._build_upsell(recommended_services, offer_engine_data)
        risk_level = self._calculate_risk_level(payload, sector_name, pain_points, recommended_services)
        confidence_score = reasoning_result.confidence_score
        opportunity_analysis = self._build_opportunity_analysis(
            payload=payload,
            sector_name=sector_name,
            recommended_services=recommended_services,
            cross_sell=cross_sell,
            upsell=upsell,
            sector_profile=sector_profile,
        )
        customer_profile = self._build_customer_profile(
            payload=payload,
            sector_name=sector_name,
            sector_profile=sector_profile,
            pain_points=pain_points,
            recommended_services=recommended_services,
            risk_level=risk_level,
        )
        customer_action_plan = self._build_action_plan(
            payload=payload,
            sector_name=sector_name,
            recommended_services=recommended_services,
            cross_sell=cross_sell,
            risk_level=risk_level,
        )

        standardized_result = self.build_standard_result(
            intelligence_response=intelligence_response,
            payload={
                "customer_segment": sector_name,
                "pain_points": pain_points,
                "recommended_services": recommended_services,
                "cross_sell": cross_sell,
                "upsell": upsell,
                "risk_level": risk_level,
                "confidence_score": confidence_score,
                "opportunity_analysis": [OpportunityItem(**item) for item in opportunity_analysis],
                "recommendation_engine": [RecommendationItem(**item) for item in recommendations[:5]],
                "customer_profile": CustomerProfile(**customer_profile),
                "customer_action_plan": customer_action_plan,
            },
        )
        shared_knowledge = standardized_result.pop("_shared_knowledge", [])
        return {
            "response": CustomerAnalyzeResponse(**standardized_result),
            "shared_knowledge": shared_knowledge,
        }

    @lru_cache(maxsize=1)
    def _load_customer_segments(self) -> Dict[str, Dict[str, List[str]]]:
        sections = self.extract_numbered_sections("knowledge/market/target-customers.md")
        profiles: Dict[str, Dict[str, List[str]]] = {}
        for title, body in sections:
            clean_title = self.clean_numbered_title(title)
            if clean_title not in SECTOR_ALIASES:
                continue
            profiles[clean_title] = {
                "needs": self.extract_bullets_after_heading(body, "الاحتياجات"),
                "pain_points": self.extract_bullets_after_heading(body, "المشكلات"),
                "motivations": self.extract_bullets_after_heading(body, "الدوافع"),
                "recommended_services": self.extract_bullets_after_heading(body, "الخدمات المناسبة"),
            }
        return profiles

    @lru_cache(maxsize=1)
    def _load_service_profiles(self) -> Dict[str, Dict[str, List[str] | str]]:
        sections = self.extract_numbered_sections("knowledge/services/services-catalog.md")
        profiles: Dict[str, Dict[str, List[str] | str]] = {}
        for title, body in sections:
            service_name = self.clean_numbered_title(title)
            profiles[service_name] = {
                "description": self.extract_text_after_heading(body, "الوصف"),
                "target_customers": self.extract_bullets_after_heading(body, "العملاء المستهدفون"),
                "problems": self.extract_bullets_after_heading(body, "المشكلات التي نحلها"),
                "deliverables": self.extract_bullets_after_heading(body, "المخرجات"),
                "cross_sell": self.extract_bullets_after_heading(body, "فرص البيع الإضافي"),
                "services_included": self.extract_bullets_after_heading(body, "الخدمات المشمولة"),
                "products": self.extract_bullets_after_heading(body, "المنتجات"),
                "uses": self.extract_bullets_after_heading(body, "الاستخدامات"),
                "body": body,
            }
        return profiles

    @lru_cache(maxsize=1)
    def _load_offer_engine_data(self) -> Dict[str, List[str]]:
        text = self.knowledge_service.read_text("knowledge/engines/offer-engine.md")
        mappings: Dict[str, List[str]] = {"upsell": [], "cross_sell": []}
        mappings["upsell"] = re.findall(r"⬅\s*([^\n]+)", text)
        cross_sell_block = self.extract_text_after_heading(text, "أمثلة")
        if cross_sell_block:
            mappings["cross_sell"] = [line.strip("- ").strip() for line in cross_sell_block.splitlines() if line.strip().startswith("-")]
        return mappings

    def _resolve_sector_profile(self, sector_input: str) -> Tuple[str, Dict[str, List[str]]]:
        profiles = self._load_customer_segments()
        normalized_input = self.normalize_arabic(sector_input)
        for sector_name, aliases in SECTOR_ALIASES.items():
            values = [sector_name, *aliases]
            if any(self.normalize_arabic(value) in normalized_input or normalized_input in self.normalize_arabic(value) for value in values):
                return sector_name, profiles.get(sector_name, {})
        return sector_input.strip(), {}

    def _analyze_customer_pain_points(
        self,
        payload: CustomerAnalyzeRequest,
        sector_profile: Dict[str, List[str]],
        shared_knowledge: List[Dict[str, str]],
    ) -> List[str]:
        pain_points = list(sector_profile.get("pain_points", []))
        combined_text = self.normalize_arabic(f"{payload.customer_description} {' '.join(payload.needs)}")
        keyword_map = {
            "تأخر": "تأخر التنفيذ والالتزام بالمواعيد.",
            "سرعة": "الحاجة إلى تنفيذ سريع دون التضحية بالجودة.",
            "جودة": "القلق من ضعف الجودة أو التشطيب النهائي.",
            "هوية": "ضعف الهوية البصرية أو عدم اتساق صورة العلامة التجارية.",
            "مورد": "تعدد الموردين والحاجة إلى جهة واحدة متكاملة.",
            "تغليف": "الحاجة إلى رفع قيمة المنتج عبر التغليف والعرض الاحترافي.",
            "مبيعات": "الحاجة إلى مواد تدعم زيادة المبيعات وتحسين الظهور.",
            "لوحات": "الحاجة إلى حضور بصري واضح في موقع النشاط.",
        }
        for token, sentence in keyword_map.items():
            if token in combined_text and sentence not in pain_points:
                pain_points.append(sentence)

        if not pain_points:
            for match in shared_knowledge[:3]:
                if match["excerpt"] not in pain_points:
                    pain_points.append(match["excerpt"])

        return pain_points[:6]

    def _recommend_services(
        self,
        payload: CustomerAnalyzeRequest,
        sector_name: str,
        sector_profile: Dict[str, List[str]],
        service_profiles: Dict[str, Dict[str, List[str] | str]],
        shared_knowledge: List[Dict[str, str]],
    ) -> List[Dict[str, str]]:
        query_tokens = self.tokenize(f"{payload.customer_description} {payload.business_size} {' '.join(payload.needs)} {sector_name}")
        evidence_text = self.normalize_arabic(" ".join(match["excerpt"] for match in shared_knowledge))
        preferred_services = set(sector_profile.get("recommended_services", []))
        recommendations = []

        for service_name, profile in service_profiles.items():
            body = self.normalize_arabic(str(profile.get("body", "")))
            score = 0
            reasons = []

            if service_name in preferred_services:
                score += 8
                reasons.append("الخدمة مذكورة ضمن الخدمات المناسبة لهذه الشريحة")

            if sector_name in profile.get("target_customers", []):
                score += 6
                reasons.append("الخدمة تستهدف هذا القطاع مباشرة")

            for token in query_tokens:
                if token and token in body:
                    score += 2

            for need in payload.needs:
                normalized_need = self.normalize_arabic(need)
                if normalized_need and normalized_need in body:
                    score += 3
                    reasons.append(f"تتوافق مع الاحتياج: {need}")

            if self.normalize_arabic(service_name) in evidence_text:
                score += 3
                reasons.append("ظهرت الخدمة ضمن الأدلة المسترجعة من النواة")

            if score <= 0:
                continue

            recommendations.append(
                {
                    "service_name": service_name,
                    "priority": self._priority_from_score(score),
                    "rationale": "؛ ".join(dict.fromkeys(reasons)) or "متوافقة مع ملف العميل الحالي",
                    "source_file": "knowledge/services/services-catalog.md",
                    "_score": score,
                }
            )

        recommendations.sort(key=lambda item: (-int(item["_score"]), item["service_name"]))
        for item in recommendations:
            item.pop("_score", None)
        return recommendations

    def _build_cross_sell(
        self,
        recommendations: List[Dict[str, str]],
        service_profiles: Dict[str, Dict[str, List[str] | str]],
        sector_name: str,
    ) -> List[str]:
        cross_sell: List[str] = []
        recommended_names = {item["service_name"] for item in recommendations[:5]}

        for item in recommendations[:4]:
            profile = service_profiles.get(item["service_name"], {})
            for extra in profile.get("cross_sell", []):
                if extra and extra.strip() and extra not in recommended_names and extra not in cross_sell:
                    cross_sell.append(extra)

        sector_package_map = {
            "المطاعم والكافيهات": "حلول المطاعم والكافيهات",
            "المدارس والجامعات": "حلول المدارس والجامعات",
        }
        sector_package = sector_package_map.get(sector_name)
        if sector_package and sector_package not in recommended_names and sector_package not in cross_sell:
            cross_sell.insert(0, sector_package)

        return cross_sell[:5]

    def _build_reasoned_recommended_services(self, recommendations: List[Dict[str, str]], reasoning_result) -> List[str]:
        ordered = []
        if reasoning_result.proposed_decision:
            ordered.append(reasoning_result.proposed_decision)

        for alternative in reasoning_result.alternatives:
            if alternative.label not in ordered:
                ordered.append(alternative.label)

        for item in recommendations:
            service_name = item["service_name"]
            if service_name not in ordered:
                ordered.append(service_name)

        return ordered[:5]

    def _build_upsell(self, recommended_services: List[str], offer_engine_data: Dict[str, List[str]]) -> List[str]:
        upsell: List[str] = []
        mapping_rules = {
            "تصميم الشعارات": "هوية بصرية كاملة",
            "التصميم الجرافيكي": "تطوير هوية بصرية كاملة",
            "الاستيكرات والملصقات": "تغليف متكامل",
            "اللوحات الإعلانية": "تطوير واجهة كاملة",
            "الهدايا الدعائية": "تشطيبات أعلى أو تغليف مخصص للهدية",
        }
        for service_name in recommended_services:
            mapped = mapping_rules.get(service_name)
            if mapped and mapped not in upsell:
                upsell.append(mapped)

        for value in offer_engine_data.get("upsell", []):
            if value not in upsell:
                upsell.append(value)

        return upsell[:5]

    def _calculate_risk_level(
        self,
        payload: CustomerAnalyzeRequest,
        sector_name: str,
        pain_points: List[str],
        recommended_services: List[str],
    ) -> str:
        score = 0
        description_text = self.normalize_arabic(payload.customer_description)
        if sector_name == payload.sector.strip() and sector_name not in SECTOR_ALIASES:
            score += 2
        if not payload.needs:
            score += 2
        if len(recommended_services) < 2:
            score += 1
        if sector_name in LOW_PRIORITY_SECTORS:
            score += 1
        if any(term in description_text for term in ["رخيص", "أقل سعر", "ميزانية", "سعر"]):
            score += 1
        if any(term in description_text for term in ["مستعجل", "عاجل", "فوري"]):
            score += 1
        if len(pain_points) >= 5:
            score += 1
        if sector_name in HIGH_PRIORITY_SECTORS and len(payload.needs) >= 2:
            score -= 1

        if score >= 4:
            return "High"
        if score >= 2:
            return "Medium"
        return "Low"

    def _calculate_confidence_score(
        self,
        payload: CustomerAnalyzeRequest,
        sector_profile: Dict[str, List[str]],
        shared_knowledge: List[Dict[str, str]],
        recommended_services: List[str],
    ) -> float:
        base_score = 30 if sector_profile else 10
        needs_text = self.normalize_arabic(" ".join(payload.needs))
        sector_needs = [self.normalize_arabic(item) for item in sector_profile.get("needs", [])]
        matched_needs = sum(1 for need in sector_needs if need and need in needs_text)
        return self.calculate_confidence_score(
            base_score=base_score,
            signals=[
                min(25, matched_needs * 8),
                min(25, len(recommended_services) * 5),
                min(20, len(shared_knowledge) * 2),
            ],
        )

    def _build_opportunity_analysis(
        self,
        payload: CustomerAnalyzeRequest,
        sector_name: str,
        recommended_services: List[str],
        cross_sell: List[str],
        upsell: List[str],
        sector_profile: Dict[str, List[str]],
    ) -> List[Dict[str, str]]:
        opportunities: List[Dict[str, str]] = []

        if recommended_services:
            opportunities.append(
                {
                    "title": f"فرصة حل أساسي لقطاع {sector_name}",
                    "opportunity_type": "core-solution",
                    "priority": "High",
                    "rationale": f"احتياجات العميل الحالية تتقاطع مع {', '.join(recommended_services[:3])}",
                    "related_services": recommended_services[:3],
                }
            )

        if cross_sell:
            opportunities.append(
                {
                    "title": "فرصة Cross-Sell مكملة",
                    "opportunity_type": "cross-sell",
                    "priority": "High" if len(cross_sell) >= 2 else "Medium",
                    "rationale": "ملف العميل يسمح بتجميع خدمات مترابطة بدل بيع خدمة منفصلة فقط",
                    "related_services": cross_sell[:3],
                }
            )

        if upsell:
            opportunities.append(
                {
                    "title": "فرصة Upsell لرفع قيمة الصفقة",
                    "opportunity_type": "upsell",
                    "priority": "Medium",
                    "rationale": "يمكن رفع القيمة عبر باقة أعلى أو مخرجات أكثر اكتمالاً وفق قواعد Offer Engine",
                    "related_services": upsell[:3],
                }
            )

        motivations = sector_profile.get("motivations", [])
        if motivations:
            opportunities.append(
                {
                    "title": "فرصة ربط الحل بالدافع الشرائي",
                    "opportunity_type": "sales-angle",
                    "priority": "Medium",
                    "rationale": f"الزاوية الأنسب لهذا القطاع ترتبط بـ {', '.join(motivations[:2])}",
                    "related_services": recommended_services[:2],
                }
            )

        return opportunities[:4]

    def _build_customer_profile(
        self,
        payload: CustomerAnalyzeRequest,
        sector_name: str,
        sector_profile: Dict[str, List[str]],
        pain_points: List[str],
        recommended_services: List[str],
        risk_level: str,
    ) -> Dict[str, object]:
        summary = (
            f"العميل ينتمي إلى شريحة {sector_name} بحجم نشاط {payload.business_size}، "
            f"ويبحث عن {', '.join(payload.needs[:3]) if payload.needs else 'حل مناسب'} مع تركيز على نتائج عملية قابلة للتنفيذ."
        )
        likely_objections = [
            "الحساسية تجاه السعر عند غياب توضيح القيمة.",
            "التردد قبل اتخاذ القرار إذا لم تكن الخطوات والمدة واضحة.",
        ]
        if sector_name in HIGH_PRIORITY_SECTORS:
            likely_objections.insert(0, "الحاجة إلى مورد موثوق يلتزم بالمواعيد والجودة.")

        return {
            "customer_segment": sector_name,
            "sector": sector_name,
            "business_size": payload.business_size,
            "summary": summary,
            "needs": payload.needs,
            "pain_points": pain_points,
            "buying_motivations": sector_profile.get("motivations", [])[:4],
            "likely_objections": likely_objections[:3],
            "recommended_services": recommended_services,
            "risk_level": risk_level,
        }

    def _build_action_plan(
        self,
        payload: CustomerAnalyzeRequest,
        sector_name: str,
        recommended_services: List[str],
        cross_sell: List[str],
        risk_level: str,
    ) -> List[str]:
        first_service = recommended_services[0] if recommended_services else "الحل الأنسب"
        plan = [
            f"تأكيد المشكلة الأساسية مع العميل داخل قطاع {sector_name} وربطها مباشرة بخدمة {first_service}.",
            f"تقديم توصية أولية مختصرة تشمل {', '.join(recommended_services[:3]) if recommended_services else 'الخدمات الأنسب' }.",
            "إبراز القيمة والنتيجة المتوقعة قبل مناقشة السعر التفصيلي.",
        ]
        if cross_sell:
            plan.append(f"طرح خدمة مكملة في نفس المحادثة مثل {cross_sell[0]} لرفع قيمة الفرصة.")
        if risk_level == "High":
            plan.append("قبل إرسال العرض، أجرِ تأهيلاً إضافياً للتأكد من الميزانية وموعد التنفيذ وصاحب القرار.")
        else:
            plan.append("الخطوة التالية المقترحة: إعداد عرض مخصص بمدة تنفيذ واضحة وخيار أساسي وخيار احترافي.")
        return plan[:5]

    def _priority_from_score(self, score: int) -> str:
        if score >= 14:
            return "High"
        if score >= 8:
            return "Medium"
        return "Low"
