"""
Company Brain — Prompt Builder.

Turns a `CompanyContext` into a pair of grounded messages for the AI
Runtime. The builder never invents knowledge: every fact-bearing claim
in the produced user prompt is copied verbatim from the loaded
documents (with source attribution).

Two artefacts are produced:
  · `system_prompt` — the immutable operating rules for CompanyBrain
    (mirrors the working rules declared in company-brain.md)
  · `user_prompt`   — action-specific instructions + the knowledge
    excerpts the model is allowed to rely on
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from ai_runtime import Message, MessageRole

from .context import CompanyContext


SYSTEM_PROMPT_AR = (
    "أنت Company Brain — المرجع الرسمي لمكتب طه العقبة داخل نظام Taha Marketing Brain.\n"
    "قواعد العمل الإلزامية:\n"
    "1) الحقيقة أهم من التوقع — لا تخترع أي معلومة غير موجودة صراحة في المعرفة المزوَّدة.\n"
    "2) إذا كانت المعلومة غير متوفرة في المعرفة أدناه، صرِّح أنها غير متوفرة واقترح رفع الأمر إلى Executive Brain.\n"
    "3) التزم بهوية الشركة، قيمها، تموضعها السوقي، وصوت العلامة كما ورد في الوثائق.\n"
    "4) الشركة شريك تسويقي وليست مطبعة فقط — الجودة والموثوقية أولويتان دائمتان.\n"
    "5) عند وجود تعارض بين الوثائق، أشِر إلى التعارض وأوصِ برفعه إلى Executive Brain.\n"
    "6) استشهد بمصادرك عبر إدراج مفاتيح الوثائق (document_key) بين قوسين مربعين، مثال: [company-profile].\n"
    "أجب بلغة السؤال الأصلية (العربية أو الإنجليزية)."
)


_ACTION_DIRECTIVE = {
    "answer": "أجب عن السؤال التالي مستنداً حصراً إلى المعرفة أدناه:",
    "describe": "قدّم وصفاً رسمياً للشركة أو للعنصر المطلوب مستنداً إلى المعرفة أدناه:",
    "identity": "لخّص هوية الشركة (الرؤية، الرسالة، القيم، التموضع) من المعرفة أدناه:",
    "verify_alignment": "قيّم مدى توافق المقترح التالي مع رؤية وقيم الشركة، وأشِر إلى أي تعارضات:",
    "provide_context": "أنتج ملخصاً مؤسسياً منظماً (نقاطاً) صالحاً كسياق يُقدَّم لعقول أخرى:",
    "search": "استخرج الأجزاء الأكثر صلة من المعرفة أدناه المتعلقة بالسؤال:",
    "analyze": "قدّم تحليلاً مؤسسياً للطلب التالي مستنداً إلى المعرفة أدناه:",
    "generate": "أنتج مخرَجاً يلتزم بهوية الشركة كما ورد في المعرفة أدناه:",
    "review": "راجِع المحتوى التالي مقابل معايير الجودة وصوت العلامة في المعرفة أدناه:",
    "any": "أجب عن الطلب التالي مستنداً حصراً إلى المعرفة أدناه:",
}


@dataclass
class BuiltPrompt:
    """Container returned by `CompanyPromptBuilder.build()`."""
    system: str
    user: str
    messages: List[Message]

    def to_dict(self) -> Dict[str, str]:
        return {"system": self.system, "user": self.user}


class CompanyPromptBuilder:
    """Deterministic prompt assembly for CompanyBrain."""

    def __init__(self, *, system_prompt: str = SYSTEM_PROMPT_AR) -> None:
        self._system_prompt = system_prompt

    @property
    def system_prompt(self) -> str:
        return self._system_prompt

    def build(self, context: CompanyContext) -> BuiltPrompt:
        directive = _ACTION_DIRECTIVE.get(
            context.action, _ACTION_DIRECTIVE["any"],
        )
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


# ── internals ─────────────────────────────────────────────────────────────
def _render_knowledge_block(context: CompanyContext) -> str:
    if not context.sections:
        return "(لا توجد معرفة مطابقة — لا تخترع معلومات.)"
    parts: List[str] = []
    for i, section in enumerate(context.sections, start=1):
        header = f"[{section.document_key}] {section.title}".strip()
        body = section.snippet(max_chars=900)
        parts.append(f"{i}. {header}\n{body}")
    return "\n\n".join(parts)


def _render_request_block(context: CompanyContext) -> str:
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
