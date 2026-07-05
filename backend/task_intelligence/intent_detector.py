from typing import Any, Dict, List

from .task_models import IntentDetectionResult


class IntentDetector:
    INTENT_RULES: Dict[str, List[str]] = {
        "growth_execute": ["growth", "نمو", "تنميه", "رفع المبيعات", "pipeline", "campaign + content", "growth plan"],
        "sales_intelligence": ["مبيعات", "بيع", "صفقه", "اغلاق", "pipeline", "sales"],
        "campaign_intelligence": ["حمله", "campaign", "اعلان", "promotion", "launch campaign"],
        "content_intelligence": ["محتوى", "content", "منشور", "hook", "calendar", "caption"],
        "recommendation_pricing": ["تسعير", "سعر", "pricing", "عرض سعري"],
        "recommendation_campaign": ["حمله", "campaign", "اعلان", "رساله"],
        "recommendation_services": ["خدمات", "service", "حلول", "باقه"],
        "recommendation_next_actions": ["خطوات", "next", "تنفيذ", "اجراء"],
        "recommendation_generate": ["توصيه", "recommendation", "قرار موحد"],
        "market_pricing": ["سوق" ,"تسعير السوق", "حرب اسعار"],
        "market_competitors": ["منافس", "منافسين", "competition"],
        "market_seasonality": ["موسم", "موسميه", "season"],
        "market_opportunities": ["فرص", "opportunity", "نمو"],
        "market_analysis": ["سوق", "market", "تهديد", "تحليل السوق"],
        "customer_analysis": ["عميل", "عملاء", "احتياج", "segment", "شريحه"],
    }

    CAPABILITY_INTENT_HINTS: Dict[str, str] = {
        "sales_intelligence": "sales_intelligence",
        "campaign_intelligence": "campaign_intelligence",
        "content_intelligence": "content_intelligence",
        "growth_intelligence": "growth_execute",
        "customer_intelligence": "customer_analysis",
        "market_intelligence": "market_analysis",
        "market_opportunity_intelligence": "market_opportunities",
        "competitor_intelligence": "market_competitors",
        "seasonality_intelligence": "market_seasonality",
        "market_pricing_intelligence": "market_pricing",
        "recommendation_intelligence": "recommendation_generate",
        "recommendation_services_intelligence": "recommendation_services",
        "recommendation_campaign_intelligence": "recommendation_campaign",
        "recommendation_pricing_intelligence": "recommendation_pricing",
        "recommendation_next_actions_intelligence": "recommendation_next_actions",
    }

    def detect(self, normalized_text: str, payload: Dict[str, Any], capability_hints: List[str] | None = None) -> IntentDetectionResult:
        capability_hints = capability_hints or []
        if capability_hints:
            hinted = self.CAPABILITY_INTENT_HINTS.get(capability_hints[0])
            if hinted:
                return IntentDetectionResult(
                    primary_intent=hinted,
                    candidate_intents=[hinted],
                    confidence_score=0.95,
                    reasoning=[f"تم استنتاج النية من تلميح القدرة: {capability_hints[0]}"],
                )

        scores: Dict[str, float] = {}
        reasoning: List[str] = []
        text = normalized_text.lower()
        for intent, keywords in self.INTENT_RULES.items():
            score = 0.0
            for keyword in keywords:
                if keyword in text:
                    score += 1.0
            if score:
                scores[intent] = score
                reasoning.append(f"{intent}: تطابق مع كلمات دلالية مرتبطة بالمهمة")

        if not scores:
            fallback_intent = self._fallback_intent_from_payload(payload)
            return IntentDetectionResult(
                primary_intent=fallback_intent,
                candidate_intents=[fallback_intent],
                confidence_score=0.55,
                reasoning=["تم استخدام نية افتراضية اعتمادًا على بنية الطلب"],
            )

        ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        top_intent, top_score = ordered[0]
        return IntentDetectionResult(
            primary_intent=top_intent,
            candidate_intents=[intent for intent, _ in ordered[:4]],
            confidence_score=min(0.99, 0.6 + (top_score * 0.08)),
            reasoning=reasoning[:4],
        )

    def _fallback_intent_from_payload(self, payload: Dict[str, Any]) -> str:
        if "request_text" in payload:
            return "growth_execute"
        if "customer_description" in payload:
            return "customer_analysis"
        if "sector" in payload and "objective" in payload:
            return "market_analysis"
        return "recommendation_generate"
