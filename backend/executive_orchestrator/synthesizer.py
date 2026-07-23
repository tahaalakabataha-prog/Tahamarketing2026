"""
Executive Orchestrator — Report Synthesizer.

Merges every brain's output into a single Executive Report:

  · deduplicates sources across brains,
  · detects duplicate/conflicting claims,
  · calls AI Runtime (real provider) to produce a narrative summary
    grounded in the participant outputs — never inventing new facts.

The synthesiser is stateless. It works with whatever brains happened
to participate — no hard-coded knowledge of specific brain IDs.
"""
from __future__ import annotations

from statistics import mean
from typing import Any, Dict, List, Optional, Tuple

from ai_runtime import (
    AIRuntime, ChatRequest, ChatResponse, Message, MessageRole, get_runtime,
)
from brain_framework.contracts import ParticipantResult


SYNTHESIS_SYSTEM_PROMPT = (
    "أنت Executive Orchestrator داخل نظام Taha Marketing Brain.\n"
    "دورك: دمج مخرجات عدة عقول متخصّصة في تقرير تنفيذي واحد متسق.\n"
    "قواعد الدمج:\n"
    "1) لا تخترع أي معلومة غير موجودة في مخرجات العقول أدناه.\n"
    "2) استند لكل استنتاج إلى مصادره عبر ذكر معرّف العقل بين قوسين مربعين، مثال: [customer_brain].\n"
    "3) وحّد المعلومات المتكرّرة؛ لا تكرّر النقطة ذاتها من عقلين.\n"
    "4) عند وجود تعارض بين العقول، اذكره صراحةً كنقطة تحفّظ.\n"
    "5) اجعل التقرير عملياً — عنوان، ملخّص، أهم النقاط، توصيات، مخاطر/تحفّظات.\n"
    "أجب بالعربية إن كان الطلب بالعربية، وبالإنجليزية إن كان بالإنجليزية."
)


class ReportSynthesizer:
    """Synthesises a single Executive Report from multiple brain outputs."""

    def __init__(self, runtime: Optional[AIRuntime] = None) -> None:
        self._runtime_override = runtime

    # ── public API ──
    def synthesize(
        self,
        *,
        objective: str,
        action: str,
        participants: List[ParticipantResult],
        use_ai: bool = True,
        temperature: float = 0.2,
        max_tokens: int = 900,
        correlation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        successful = [p for p in participants if p.status == "completed" and not p.errors]
        merged_output = _merge_outputs(successful)
        unified_sources = _unify_sources(successful)
        conflicts = _detect_conflicts(successful)
        confidences = [p.confidence for p in successful]
        final_confidence = _final_confidence(confidences, len(participants), len(successful))
        summary_text = _deterministic_summary(objective, successful, conflicts)

        used_ai = False
        provider: Optional[str] = None
        model: Optional[str] = None

        if use_ai and successful:
            runtime = self._runtime_override or get_runtime()
            chat_request = _build_chat_request(
                objective=objective, action=action, successful=successful,
                temperature=temperature, max_tokens=max_tokens,
                correlation_id=correlation_id,
            )
            chat_response = runtime.chat(chat_request)
            if not chat_response.error and chat_response.content.strip():
                summary_text = chat_response.content.strip()
                used_ai = True
            provider = chat_response.provider
            model = chat_response.model

        return {
            "executive_summary": summary_text,
            "merged_output": merged_output,
            "unified_sources": unified_sources,
            "conflicts": conflicts,
            "final_confidence": round(final_confidence, 4),
            "synthesis_used_ai": used_ai,
            "synthesis_provider": provider,
            "synthesis_model": model,
        }


# ── source / conflict / merge helpers ─────────────────────────────────────
def _unify_sources(successful: List[ParticipantResult]) -> List[Dict[str, Any]]:
    """Return a deduplicated list of sources across every successful brain."""
    seen: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for participant in successful:
        for src in _sources_of(participant):
            key = (src.get("document_key", ""), src.get("document_filename", ""))
            if key in seen:
                seen[key]["cited_by"].append(participant.brain_id)
            else:
                seen[key] = {
                    "document_key": src.get("document_key"),
                    "document_filename": src.get("document_filename"),
                    "cited_by": [participant.brain_id],
                }
    return list(seen.values())


def _sources_of(participant: ParticipantResult) -> List[Dict[str, Any]]:
    # Framework participants don't carry raw metadata; the participant
    # `output` may include `sources`, and its `metadata.sources` was
    # placed in `output.sources` by the brains (MarkdownDrivenBrain +
    # CompanyBrain both do this).
    sources = participant.output.get("sources")
    if isinstance(sources, list):
        return [s for s in sources if isinstance(s, dict)]
    return []


def _merge_outputs(successful: List[ParticipantResult]) -> Dict[str, Any]:
    """Compact per-brain summary — deduplicated by brain id."""
    merged: Dict[str, Any] = {}
    for p in successful:
        out = p.output or {}
        merged[p.brain_id] = {
            "answer": out.get("answer"),
            "action": out.get("action"),
            "matches_count": len(out.get("matches") or []),
            "sources": _sources_of(p),
            "confidence": p.confidence,
        }
    return merged


def _detect_conflicts(successful: List[ParticipantResult]) -> List[Dict[str, Any]]:
    """
    Very lightweight conflict detection: flag brains whose top-level
    'action' or answer polarity disagrees with the majority. Meant as a
    hint for humans — not a semantic diff.
    """
    if len(successful) < 2:
        return []
    conflicts: List[Dict[str, Any]] = []
    actions = [p.output.get("action") for p in successful if p.output.get("action")]
    if len(set(actions)) > 1:
        conflicts.append({
            "reason": "action_mismatch",
            "brains": {p.brain_id: p.output.get("action") for p in successful},
        })
    # Confidence spread — if the gap between top and bottom is big we
    # flag it so the caller knows the brains disagreed on certainty.
    confidences = [p.confidence for p in successful]
    if max(confidences) - min(confidences) > 0.3:
        conflicts.append({
            "reason": "confidence_spread",
            "min": round(min(confidences), 4),
            "max": round(max(confidences), 4),
            "spread": round(max(confidences) - min(confidences), 4),
        })
    return conflicts


def _final_confidence(
    confidences: List[float], total: int, successful: int,
) -> float:
    if not confidences:
        return 0.0
    avg = mean(confidences)
    success_ratio = successful / max(1, total)
    # Balance average confidence with how many brains actually succeeded.
    return max(0.0, min(1.0, 0.7 * avg + 0.3 * success_ratio))


def _deterministic_summary(
    objective: str,
    successful: List[ParticipantResult],
    conflicts: List[Dict[str, Any]],
) -> str:
    if not successful:
        return "(لا توجد مخرجات ناجحة من أي عقل — لا يمكن إنتاج تقرير.)"
    lines: List[str] = [
        f"الهدف: {objective}",
        "",
        f"عدد العقول المشاركة الناجحة: {len(successful)}",
    ]
    for p in successful:
        answer = (p.output.get("answer") or "").strip()
        preview = (answer[:220] + "…") if len(answer) > 220 else answer or "(بلا نص)"
        lines.append(f"- [{p.brain_id} @ conf={p.confidence:.2f}] {preview}")
    if conflicts:
        lines.append("")
        lines.append(f"تحفّظات/تعارضات: {len(conflicts)}")
        for c in conflicts:
            lines.append(f"  · {c.get('reason')}")
    return "\n".join(lines)


# ── prompt building ─────────────────────────────────────────────────────────
def _build_chat_request(
    *, objective: str, action: str, successful: List[ParticipantResult],
    temperature: float, max_tokens: int, correlation_id: Optional[str],
) -> ChatRequest:
    brain_blocks: List[str] = []
    for p in successful:
        answer = (p.output.get("answer") or "").strip()
        sources = _sources_of(p)
        src_line = ("مصادر: " + ", ".join(
            f"[{s.get('document_key','?')}]" for s in sources
        )) if sources else "مصادر: (لا شيء)"
        answer_block = answer if answer else "(هذا العقل لم يُنتج نصّاً — تجاهله في الدمج.)"
        brain_blocks.append(
            f"### {p.brain_id} (confidence={p.confidence:.2f})\n"
            f"{answer_block}\n{src_line}"
        )
    user_prompt = (
        f"الهدف: {objective}\n"
        f"الإجراء: {action}\n\n"
        f"=== مخرجات العقول المتخصّصة ===\n"
        + "\n\n".join(brain_blocks)
        + "\n\n"
        f"=== تعليمات الإخراج ===\n"
        f"1) قدّم تقريراً تنفيذياً واحداً باللغة نفسها للهدف.\n"
        f"2) هيكل التقرير: 'العنوان' + 'ملخّص تنفيذي' + 'أهم النقاط' + 'توصيات' + 'مخاطر/تحفّظات'.\n"
        f"3) استشهد بمعرّفات العقول بين قوسين مربعين، مثل [customer_brain].\n"
        f"4) لا تُضِف حقائق غير موجودة في مخرجات العقول أعلاه."
    )
    return ChatRequest(
        messages=[
            Message(role=MessageRole.SYSTEM, content=SYNTHESIS_SYSTEM_PROMPT),
            Message(role=MessageRole.USER, content=user_prompt),
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        correlation_id=correlation_id,
        metadata={"role": "executive_orchestrator_synthesis"},
    )
