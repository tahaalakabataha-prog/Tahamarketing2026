"""
Markdown-Driven Brain — Prompt Builder.

Turns a `RequestContext` into a pair of grounded messages for the AI
Runtime. The builder never invents knowledge: every fact-bearing claim
in the produced user prompt is copied verbatim from the loaded
documents (with source attribution).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from ai_runtime import Message, MessageRole

from .config import BrainConfig, DEFAULT_SYSTEM_PROMPT_TEMPLATE
from .context import RequestContext


DEFAULT_ACTION_DIRECTIVE: Dict[str, str] = {
    "answer": "أجب عن السؤال التالي مستنداً حصراً إلى المعرفة أدناه:",
    "describe": "قدّم وصفاً رسمياً للعنصر المطلوب مستنداً إلى المعرفة أدناه:",
    "identity": "لخّص الهوية (الرؤية، الرسالة، القيم، التموضع) من المعرفة أدناه:",
    "verify_alignment": "قيّم مدى توافق المقترح التالي مع رؤية وقيم الشركة، وأشِر إلى أي تعارضات:",
    "provide_context": "أنتج ملخصاً منظماً (نقاطاً) صالحاً كسياق يُقدَّم لعقول أخرى:",
    "search": "استخرج الأجزاء الأكثر صلة من المعرفة أدناه المتعلقة بالسؤال:",
    "analyze": "قدّم تحليلاً للطلب التالي مستنداً إلى المعرفة أدناه:",
    "generate": "أنتج مخرَجاً يلتزم بالهوية كما ورد في المعرفة أدناه:",
    "review": "راجِع المحتوى التالي مقابل المعايير الموجودة في المعرفة أدناه:",
    "plan": "ضع خطة عمل مستندة إلى المعرفة أدناه:",
    "any": "أجب عن الطلب التالي مستنداً حصراً إلى المعرفة أدناه:",
}


@dataclass
class BuiltPrompt:
    """Container returned by `MarkdownPromptBuilder.build()`."""
    system: str
    user: str
    messages: List[Message]

    def to_dict(self) -> Dict[str, str]:
        return {"system": self.system, "user": self.user}


class MarkdownPromptBuilder:
    """Deterministic prompt assembly for any markdown-driven brain."""

    def __init__(self, config: BrainConfig) -> None:
        self._config = config
        self._system_prompt = config.system_prompt or _render_default_system_prompt(config)
        self._directives = dict(DEFAULT_ACTION_DIRECTIVE)
        if config.action_directives:
            self._directives.update({str(k): str(v) for k, v in config.action_directives.items()})

    @property
    def system_prompt(self) -> str:
        return self._system_prompt

    def build(self, context: RequestContext) -> BuiltPrompt:
        directive = self._directives.get(context.action, self._directives["any"])
        knowledge_block = _render_knowledge_block(context)
        request_block = _render_request_block(context)
        user_prompt = (
            f"{directive}\n\n"
            f"=== طلب المستخدم ===\n{request_block}\n\n"
            f"=== المعرفة المتاحة (استند إليها حصراً) ===\n{knowledge_block}\n\n"
            f"=== تعليمات الإخراج ===\n"
            f"- التزم بالحقائق المذكورة أعلاه فقط.\n"
            f"- استشهد بمصادرك بين قوسين مربعين، مثل [company-profile].\n"
            f"- إذا لم تكفِ المعرفة، صرِّح بذلك بوضوح."
        )
        messages = [
            Message(role=MessageRole.SYSTEM, content=self._system_prompt),
            Message(role=MessageRole.USER, content=user_prompt),
        ]
        return BuiltPrompt(system=self._system_prompt, user=user_prompt, messages=messages)


# ── helpers ────────────────────────────────────────────────────────────────
def _render_default_system_prompt(config: BrainConfig) -> str:
    return DEFAULT_SYSTEM_PROMPT_TEMPLATE.format(
        name=config.name or config.brain_id,
        specialty=config.specialty or config.description or "غير محدد",
    )


def _render_knowledge_block(context: RequestContext) -> str:
    if not context.sections:
        return "(لا توجد معرفة مطابقة — لا تخترع معلومات.)"
    parts: List[str] = []
    for i, section in enumerate(context.sections, start=1):
        header = f"[{section.document_key}] {section.title}".strip()
        body = section.snippet(max_chars=900)
        parts.append(f"{i}. {header}\n{body}")
    return "\n\n".join(parts)


def _render_request_block(context: RequestContext) -> str:
    parts: List[str] = []
    if context.question:
        parts.append(f"السؤال: {context.question}")
    if context.topics:
        parts.append("المواضيع: " + "، ".join(context.topics))
    if context.focus_documents:
        parts.append("الوثائق المُركَّز عليها: " + "، ".join(context.focus_documents))
    if not parts:
        parts.append(f"الإجراء المطلوب: {context.action}")
    return "\n".join(parts)
