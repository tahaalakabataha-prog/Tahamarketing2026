"""
AI Runtime — Prompt Manager & Registry.

Prompts are declared as `PromptTemplate(name, system, user, variables)`.
Rendering substitutes `{variable}` placeholders and produces a list of
`Message`s ready for a `ChatRequest`. Missing variables raise — silent
substitution is dangerous for prompts.

A `PromptRegistry` singleton is seeded with production-ready templates
for the current V1 capabilities so services can migrate incrementally.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .contracts import Message, MessageRole


_VARIABLE_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class PromptTemplateError(Exception):
    pass


@dataclass(frozen=True)
class PromptTemplate:
    name: str
    system: str
    user: str
    variables: List[str] = field(default_factory=list)
    description: str = ""
    output_format: str = "text"       # "text" | "json"
    tags: List[str] = field(default_factory=list)

    def declared_variables(self) -> List[str]:
        """Return the actual `{var}` placeholders found in system+user."""
        found = set(_VARIABLE_RE.findall(self.system)) | set(_VARIABLE_RE.findall(self.user))
        return sorted(found)


def _substitute(text: str, values: Dict[str, Any]) -> str:
    def _replace(match: "re.Match[str]") -> str:
        key = match.group(1)
        if key not in values:
            raise PromptTemplateError(f"missing variable '{key}'")
        raw = values[key]
        if isinstance(raw, (list, tuple)):
            return ", ".join(str(item) for item in raw)
        if isinstance(raw, dict):
            return "\n".join(f"- {k}: {v}" for k, v in raw.items())
        return str(raw)
    return _VARIABLE_RE.sub(_replace, text)


class PromptManager:
    """Renders a `PromptTemplate` into a list of `Message`s."""

    def render(self, template: PromptTemplate, values: Dict[str, Any]) -> List[Message]:
        messages: List[Message] = []
        if template.system:
            messages.append(Message(role=MessageRole.SYSTEM, content=_substitute(template.system, values)))
        if template.user:
            messages.append(Message(role=MessageRole.USER, content=_substitute(template.user, values)))
        return messages


class PromptRegistry:
    def __init__(self) -> None:
        self._templates: Dict[str, PromptTemplate] = {}
        self._lock = threading.Lock()

    def register(self, template: PromptTemplate, *, overwrite: bool = False) -> PromptTemplate:
        with self._lock:
            if template.name in self._templates and not overwrite:
                raise PromptTemplateError(f"prompt '{template.name}' already registered")
            self._templates[template.name] = template
            return template

    def get(self, name: str) -> PromptTemplate:
        with self._lock:
            template = self._templates.get(name)
        if template is None:
            raise PromptTemplateError(f"prompt '{name}' not found")
        return template

    def list_all(self, *, tag: Optional[str] = None) -> List[PromptTemplate]:
        with self._lock:
            values = list(self._templates.values())
        if tag is None:
            return sorted(values, key=lambda t: t.name)
        return sorted([t for t in values if tag in t.tags], key=lambda t: t.name)

    def unregister(self, name: str) -> None:
        with self._lock:
            self._templates.pop(name, None)

    def clear(self) -> None:
        with self._lock:
            self._templates.clear()


# ── built-in templates (Marketing OS) ──────────────────────────────────────
_BUILTIN = [
    PromptTemplate(
        name="marketing.customer_analysis",
        description="Deep customer segment analysis producing structured JSON.",
        system=(
            "أنت محلل تسويقي بخبرة 15 سنة في السوق العربي. تعمل داخل Marketing OS متكامل. "
            "تعيد الإجابة بصيغة JSON صحيحة بلا نص إضافي."
        ),
        user=(
            "حلّل العميل التالي وأعد الشريحة، المشكلات، الدوافع، الخدمات المقترحة، ودرجة الثقة.\n"
            "الوصف: {customer_description}\nالقطاع: {sector}\nحجم النشاط: {business_size}\nالاحتياجات: {needs}\n"
            "أعد النتيجة بصيغة JSON بالمفاتيح: customer_segment, pain_points[], "
            "buying_motivations[], recommended_services[], confidence_score."
        ),
        variables=["customer_description", "sector", "business_size", "needs"],
        output_format="json",
        tags=["marketing", "customer"],
    ),
    PromptTemplate(
        name="marketing.market_analysis",
        description="Market landscape + competitors + opportunities → JSON.",
        system=(
            "أنت خبير أبحاث سوق. تعيد النتيجة كـ JSON فقط بلا شرح."
        ),
        user=(
            "حلّل السوق التالي:\nالقطاع: {sector}\nالسياق: {business_context}\n"
            "أعد JSON بالمفاتيح: market_summary, key_opportunities[], key_competitors[], "
            "seasonality_notes[], pricing_signals[], confidence_score."
        ),
        variables=["sector", "business_context"],
        output_format="json",
        tags=["marketing", "market"],
    ),
    PromptTemplate(
        name="marketing.content_generation",
        description="Marketing copy (Arabic-first).",
        system=(
            "أنت كاتب محتوى تسويقي عربي محترف. اكتب بلغة واضحة ومقنعة، ومركّزة على النتائج."
        ),
        user=(
            "اكتب نصًا تسويقيًا للاستخدام في {channel} حول:\n{topic}\n"
            "الجمهور المستهدف: {audience}\nنبرة العلامة: {brand_voice}\n"
            "الطول المطلوب: {length}\nاحتوِ على دعوة إجراء (CTA) واضحة."
        ),
        variables=["channel", "topic", "audience", "brand_voice", "length"],
        output_format="text",
        tags=["marketing", "content"],
    ),
    PromptTemplate(
        name="marketing.strategy_synthesis",
        description="Growth strategy from multi-service context (structured JSON).",
        system=(
            "أنت مدير تسويق تنفيذي داخل Marketing OS. مهمتك دمج التحليلات في قرار قابل للتنفيذ. "
            "أعد النتيجة كـ JSON فقط."
        ),
        user=(
            "اعتمد على السياق التالي:\n"
            "تحليل العميل: {customer_analysis}\n"
            "قراءة السوق: {market_analysis}\n"
            "التوصية: {recommendation}\n"
            "أعد JSON بالمفاتيح: north_star_goal, growth_decision, immediate_actions[], "
            "campaign_focus, content_plan[], confidence_score, reasoning[]."
        ),
        variables=["customer_analysis", "market_analysis", "recommendation"],
        output_format="json",
        tags=["marketing", "strategy"],
    ),
    PromptTemplate(
        name="marketing.image_brief",
        description="Convert marketing intent into an image-generation brief.",
        system="أنت مدير فني. تحوّل الفكرة التسويقية إلى Prompt احترافي لتوليد الصور.",
        user=(
            "الفكرة: {concept}\nالعلامة: {brand}\nالجمهور: {audience}\n"
            "أعد وصفًا بصريًا مفصّلًا (Prompt) بالإنجليزية بلا شرح إضافي."
        ),
        variables=["concept", "brand", "audience"],
        output_format="text",
        tags=["marketing", "image"],
    ),
]


def build_default_registry() -> PromptRegistry:
    registry = PromptRegistry()
    for template in _BUILTIN:
        registry.register(template, overwrite=True)
    return registry
