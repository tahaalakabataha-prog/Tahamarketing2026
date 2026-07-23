"""
Company Brain — Context Builder.

For every incoming `BrainRequest` the CompanyBrain builds a `CompanyContext`
that packages exactly what the AI Runtime needs to answer using the
company's own knowledge — no more, no less.

The builder blends three signals:
  · the *action* (analyze / describe / verify_alignment / …)
  · the *inputs* (question, topics, focus_documents, …)
  · the *knowledge index* (which sections are relevant)

Nothing here calls the LLM; it just prepares grounding material.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from .index import CompanyKnowledgeIndex, KnowledgeSection


# Actions the CompanyBrain understands. Any other action falls back to
# a generic "answer with company knowledge" template.
SUPPORTED_ACTIONS = (
    "answer",              # answer a question about the company
    "describe",            # describe the company / a service
    "identity",            # return identity / positioning info
    "verify_alignment",    # verify a proposal against company values
    "provide_context",     # produce a knowledge digest for another brain
    "search",              # keyword search into knowledge
    "analyze",             # generic analysis grounded in knowledge
    "generate",            # generic generation grounded in knowledge
    "review",              # review content against brand / policy
    "any",                 # accepted for compatibility
)

# Action → seed topics used to hydrate the index if no explicit topic
# was provided by the caller.
_ACTION_TOPICS: Dict[str, List[str]] = {
    "identity": ["الرؤية", "الرسالة", "القيم", "الهوية", "التموضع"],
    "describe": ["الشركة", "الخدمات", "التعريف", "الوصف"],
    "verify_alignment": ["القيم", "الرؤية", "التوافق", "الجودة"],
    "provide_context": ["الشركة", "الهوية", "الخدمات"],
    "review": ["الجودة", "القيم", "الصوت", "برأند", "المعايير"],
}


@dataclass
class CompanyContext:
    """Structured context assembled for a single request."""
    request_id: Optional[str]
    action: str
    question: str = ""
    topics: List[str] = field(default_factory=list)
    focus_documents: List[str] = field(default_factory=list)
    sections: List[KnowledgeSection] = field(default_factory=list)
    supplementary: Dict[str, Any] = field(default_factory=dict)
    assembled_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def is_empty(self) -> bool:
        return not self.sections

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "action": self.action,
            "question": self.question,
            "topics": list(self.topics),
            "focus_documents": list(self.focus_documents),
            "assembled_at": self.assembled_at.isoformat(),
            "sections": [s.to_dict() for s in self.sections],
            "supplementary": dict(self.supplementary),
        }


class CompanyContextBuilder:
    """Dynamically builds a `CompanyContext` per request."""

    def __init__(self, index: CompanyKnowledgeIndex) -> None:
        self._index = index

    @property
    def index(self) -> CompanyKnowledgeIndex:
        return self._index

    def build(
        self,
        *,
        request_id: Optional[str],
        action: str,
        inputs: Dict[str, Any],
        max_sections: int = 6,
    ) -> CompanyContext:
        question = str(inputs.get("question") or inputs.get("query")
                       or inputs.get("prompt") or inputs.get("objective") or "").strip()
        topics = _string_list(inputs.get("topics"))
        focus_documents = _string_list(inputs.get("focus_documents"))
        sections = self._resolve_sections(
            action=action, question=question, topics=topics,
            focus_documents=focus_documents, max_sections=max_sections,
        )
        supplementary = {
            "documents_indexed": self._index.documents(),
            "sections_indexed": self._index.size(),
        }
        return CompanyContext(
            request_id=request_id,
            action=action,
            question=question,
            topics=list(topics),
            focus_documents=list(focus_documents),
            sections=sections,
            supplementary=supplementary,
        )

    # ── internals ──
    def _resolve_sections(
        self,
        *,
        action: str,
        question: str,
        topics: List[str],
        focus_documents: List[str],
        max_sections: int,
    ) -> List[KnowledgeSection]:
        allowed_docs = list(focus_documents) if focus_documents else None
        # 1. Direct question search.
        collected: List[KnowledgeSection] = []
        seen: set[str] = set()
        if question:
            for section, _ in self._index.search(
                question, limit=max_sections, document_keys=allowed_docs,
            ):
                if section.id not in seen:
                    seen.add(section.id)
                    collected.append(section)
        # 2. Topic-driven hydration.
        if len(collected) < max_sections:
            seed_topics: List[str] = list(topics) or _ACTION_TOPICS.get(action, [])
            for section in self._index.top_sections_for_topics(
                seed_topics, per_topic=2, overall_limit=max_sections,
            ):
                if section.id in seen:
                    continue
                if allowed_docs and section.document_key not in allowed_docs:
                    continue
                seen.add(section.id)
                collected.append(section)
                if len(collected) >= max_sections:
                    break
        # 3. Fallback: pull spec sections so we always have grounding.
        if not collected:
            for section in self._index.sections_of("company-brain")[:max_sections]:
                collected.append(section)
        return collected[:max_sections]


def _string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, Iterable):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value)]
