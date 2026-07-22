"""
Executive Intelligence — Analyzers.

Three analyzers run in sequence at the beginning of every executive run:

  · TaskAnalyzer   → normalises the objective, extracts entities, picks
                     a category and a set of required capabilities.
  · GoalAnalyzer   → derives the primary + sub-goals, success criteria,
                     KPIs, audience.
  · RiskAnalyzer   → returns an overall risk level plus factor list.

All three are rule-based and deterministic. They never call the network.
They exist so the Executive can reason about a request BEFORE any brain
is invoked.
"""
from __future__ import annotations

import re
from typing import Dict, List

from .contracts import (
    AnalyzedGoal,
    AnalyzedTask,
    ExecutiveRequest,
    GoalKPI,
    RiskAssessment,
    RiskFactor,
    RiskLevel,
    TaskCategory,
)


# ─── shared vocabulary ─────────────────────────────────────────────────────
_KEYWORD_CATEGORY: Dict[TaskCategory, List[str]] = {
    TaskCategory.ANALYSIS: [
        "analy", "تحليل", "تقييم", "understand", "فهم", "أرقام", "بيانات", "قياس",
    ],
    TaskCategory.STRATEGY: [
        "strateg", "استراتيج", "خطة", "خارطة", "roadmap", "plan", "growth", "نمو",
    ],
    TaskCategory.CONTENT: [
        "content", "محتوى", "post", "caption", "copy", "منشور", "نص", "مقال", "blog",
    ],
    TaskCategory.CAMPAIGN: [
        "campaign", "حملة", "launch", "إطلاق", "ads", "إعلان", "promotion", "ترويج",
    ],
    TaskCategory.CREATIVE: [
        "creative", "إبداع", "design", "تصميم", "image", "صورة", "logo", "شعار",
        "video", "فيديو", "brand", "هوية",
    ],
    TaskCategory.OPERATIONS: [
        "operation", "تشغيل", "workflow", "process", "عملية", "schedule", "جدولة",
    ],
    TaskCategory.RESEARCH: [
        "research", "بحث", "market", "سوق", "منافس", "competitor", "trend", "توجه",
    ],
    TaskCategory.ADVISORY: [
        "advice", "استشار", "توصي", "recommend", "suggest", "أوصي", "نصيحة",
    ],
}


_CAPABILITY_MAP: Dict[TaskCategory, List[str]] = {
    TaskCategory.ANALYSIS: ["customer_intelligence", "market_intelligence"],
    TaskCategory.STRATEGY: ["strategy_intelligence", "growth_intelligence"],
    TaskCategory.CONTENT: ["content_intelligence"],
    TaskCategory.CAMPAIGN: ["campaign_intelligence"],
    TaskCategory.CREATIVE: ["creative_intelligence", "content_intelligence"],
    TaskCategory.OPERATIONS: ["operations_intelligence"],
    TaskCategory.RESEARCH: ["market_intelligence", "competitor_intelligence"],
    TaskCategory.ADVISORY: ["recommendation_intelligence"],
    TaskCategory.UNKNOWN: ["null_brain"],
}


_INTENT_TABLE: Dict[str, List[str]] = {
    "growth_execute": ["نمو", "grow", "growth", "توسع"],
    "market_analyze": ["سوق", "market", "منافس", "competitor"],
    "customer_analyze": ["عميل", "customer", "زبون", "شريحة"],
    "content_generate": ["محتوى", "content", "post", "منشور", "نص"],
    "campaign_build": ["حملة", "campaign", "إعلان", "ads"],
    "creative_produce": ["تصميم", "creative", "design", "شعار", "logo", "صورة"],
    "recommendation_generate": ["توصي", "recommend", "أوصي"],
    "strategy_synthesize": ["استراتيج", "strategy", "خطة"],
}


_ARABIC_STOPWORDS = {
    "من", "إلى", "على", "عن", "في", "و", "أو", "هو", "هي", "هم", "أنا", "أنت",
    "لك", "لي", "له", "لها", "ما", "لا", "أن", "إن", "الذي", "التي", "هذا",
    "هذه", "ذلك", "تلك",
}


def _tokenize(text: str) -> List[str]:
    text = (text or "").strip().lower()
    parts = re.findall(r"[\w\u0600-\u06FF]{2,}", text, flags=re.UNICODE)
    return [p for p in parts if p not in _ARABIC_STOPWORDS]


def _normalize(text: str) -> str:
    normalized = re.sub(r"\s+", " ", (text or "")).strip()
    return normalized


# ─── Task analyzer ─────────────────────────────────────────────────────────
class TaskAnalyzer:
    """Rule-based classifier that produces an `AnalyzedTask`."""

    def analyze(self, request: ExecutiveRequest) -> AnalyzedTask:
        normalized = _normalize(request.objective)
        tokens = _tokenize(normalized)
        keyword_set = set(tokens)

        # 1. category
        category_scores: Dict[TaskCategory, int] = {}
        for category, keywords in _KEYWORD_CATEGORY.items():
            score = sum(1 for kw in keywords if any(kw in tok for tok in keyword_set))
            if score > 0:
                category_scores[category] = score
        category = max(category_scores, key=category_scores.get) if category_scores else TaskCategory.UNKNOWN

        # 2. intent
        detected_intent = "unknown"
        for intent, patterns in _INTENT_TABLE.items():
            if any(any(p in tok for tok in keyword_set) for p in patterns):
                detected_intent = intent
                break

        # 3. entities
        entities: Dict[str, object] = {}
        for context_key in ("sector", "business_size", "audience", "brand", "channel", "budget"):
            if context_key in request.context:
                entities[context_key] = request.context[context_key]
        # naive extraction of a leading noun-phrase-like word
        entities["seed_terms"] = tokens[:6]

        # 4. capabilities
        required_capabilities = list(_CAPABILITY_MAP.get(category, ["null_brain"]))

        # 5. complexity/ambiguity heuristics
        complexity = min(1.0, len(tokens) / 40.0)
        ambiguity = 0.6 if category is TaskCategory.UNKNOWN else max(0.0, 0.4 - len(tokens) / 100.0)

        reasoning = [
            f"category={category.value} score={category_scores.get(category, 0)}",
            f"intent={detected_intent}",
            f"tokens={len(tokens)}",
        ]

        return AnalyzedTask(
            request_id=request.request_id,
            category=category,
            normalized_objective=normalized,
            entities=entities,
            detected_intent=detected_intent,
            keywords=tokens[:16],
            required_capabilities=required_capabilities,
            complexity_score=round(complexity, 3),
            ambiguity_score=round(ambiguity, 3),
            reasoning=reasoning,
        )


# ─── Goal analyzer ─────────────────────────────────────────────────────────
_GOAL_HINTS: Dict[str, str] = {
    "زيادة": "increase",
    "increase": "increase",
    "خفض": "reduce",
    "reduce": "reduce",
    "بناء": "build",
    "build": "build",
    "إطلاق": "launch",
    "launch": "launch",
    "تصميم": "create",
    "create": "create",
    "تحسين": "improve",
    "improve": "improve",
}


class GoalAnalyzer:
    """Extracts primary/sub-goals + KPIs + success criteria."""

    def analyze(self, request: ExecutiveRequest, task: AnalyzedTask) -> AnalyzedGoal:
        objective = task.normalized_objective
        tokens = task.keywords
        # primary goal — attempt to detect a verb hint
        verb = "achieve"
        for token in tokens:
            for arabic_or_english, canonical in _GOAL_HINTS.items():
                if arabic_or_english in token:
                    verb = canonical
                    break
            if verb != "achieve":
                break
        primary_goal = f"{verb}: {objective[:180]}" if objective else "achieve"

        # sub-goals from category
        sub_goals: List[str] = []
        if task.category is TaskCategory.STRATEGY:
            sub_goals = ["understand customer", "map market", "select levers", "build roadmap"]
        elif task.category is TaskCategory.CONTENT:
            sub_goals = ["identify audience", "select format", "draft content", "polish CTA"]
        elif task.category is TaskCategory.CAMPAIGN:
            sub_goals = ["define audience", "shape offer", "select channels", "budget mix"]
        elif task.category is TaskCategory.CREATIVE:
            sub_goals = ["clarify brand voice", "generate concepts", "select direction"]
        elif task.category is TaskCategory.RESEARCH:
            sub_goals = ["scope questions", "collect signals", "synthesise findings"]
        elif task.category is TaskCategory.ANALYSIS:
            sub_goals = ["gather data", "run analysis", "surface insights"]
        elif task.category is TaskCategory.ADVISORY:
            sub_goals = ["understand situation", "shortlist options", "recommend action"]
        else:
            sub_goals = ["clarify intent", "select an approach"]

        # success criteria + KPIs
        success_criteria = [
            f"quality score ≥ {70}",
            "no unresolved errors",
            "at least one concrete next action",
        ]
        kpis: List[GoalKPI] = []
        if task.category is TaskCategory.STRATEGY:
            kpis = [GoalKPI(name="confidence", target=">=80", unit="%"),
                    GoalKPI(name="steps_delivered", target=">=3", unit="count")]
        elif task.category is TaskCategory.CONTENT:
            kpis = [GoalKPI(name="pieces_delivered", target=">=1", unit="count")]
        else:
            kpis = [GoalKPI(name="confidence", target=">=70", unit="%")]

        audience = request.context.get("audience")

        return AnalyzedGoal(
            request_id=request.request_id,
            primary_goal=primary_goal,
            sub_goals=sub_goals,
            success_criteria=success_criteria,
            kpis=kpis,
            audience=str(audience) if audience else None,
            reasoning=[f"verb={verb}", f"category={task.category.value}"],
        )


# ─── Risk analyzer ─────────────────────────────────────────────────────────
_HIGH_RISK_TERMS = {"payment", "دفع", "legal", "قانوني", "medical", "طبي",
                    "children", "أطفال", "finance", "مالي", "invest", "استثمار"}


class RiskAnalyzer:
    """Deterministic risk profile from task + request signals."""

    def analyze(self, request: ExecutiveRequest, task: AnalyzedTask) -> RiskAssessment:
        factors: List[RiskFactor] = []
        score = 0.0

        if task.ambiguity_score > 0.5:
            factors.append(RiskFactor(
                factor="ambiguous_objective", severity=RiskLevel.MEDIUM,
                mitigation="ask a clarifying question before executing",
            ))
            score += 0.3

        combined_terms = set(task.keywords)
        combined_terms.update(str(v).lower() for v in request.context.values() if isinstance(v, str))
        if combined_terms & _HIGH_RISK_TERMS:
            factors.append(RiskFactor(
                factor="sensitive_domain", severity=RiskLevel.HIGH,
                mitigation="require human approval before final delivery",
            ))
            score += 0.5

        if task.category is TaskCategory.UNKNOWN:
            factors.append(RiskFactor(
                factor="unclassified_task", severity=RiskLevel.MEDIUM,
                mitigation="fall back to conservative strategy",
            ))
            score += 0.2

        if not request.constraints and task.complexity_score > 0.7:
            factors.append(RiskFactor(
                factor="complex_without_constraints", severity=RiskLevel.LOW,
                mitigation="prompt for explicit constraints",
            ))
            score += 0.1

        if score >= 0.7:
            overall = RiskLevel.HIGH
        elif score >= 0.4:
            overall = RiskLevel.MEDIUM
        else:
            overall = RiskLevel.LOW

        return RiskAssessment(
            request_id=request.request_id,
            overall=overall,
            factors=factors,
            score=round(min(1.0, score), 3),
        )
