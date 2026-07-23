"""
Markdown-Driven Brain — Context Builder.

Turns a `BrainRequest` (action + inputs) into a `RequestContext`
that packages exactly the knowledge sections the brain is allowed
to use to answer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from .config import BrainConfig
from .index import KnowledgeSection, MarkdownKnowledgeIndex


# Default topic seeds keyed by action — brains may override via
# `BrainConfig.action_topics`.
DEFAULT_ACTION_TOPICS: Dict[str, List[str]] = {
    "identity": ["الرؤية", "الرسالة", "القيم", "الهوية", "التموضع"],
    "describe": ["الشركة", "الخدمات", "التعريف", "الوصف"],
    "verify_alignment": ["القيم", "الرؤية", "التوافق", "الجودة"],
    "provide_context": ["الشركة", "الهوية", "الخدمات"],
    "review": ["الجودة", "القيم", "المعايير"],
    "plan": ["الأهداف", "الخطة", "المراحل"],
}


@dataclass
class RequestContext:
    """Structured context assembled for a single request."""
    brain_id: str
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
            "brain_id": self.brain_id,
            "request_id": self.request_id,
            "action": self.action,
            "question": self.question,
            "topics": list(self.topics),
            "focus_documents": list(self.focus_documents),
            "assembled_at": self.assembled_at.isoformat(),
            "sections": [s.to_dict() for s in self.sections],
            "supplementary": dict(self.supplementary),
        }


class MarkdownContextBuilder:
    """Dynamically builds a `RequestContext` per request."""

    def __init__(self, config: BrainConfig, index: MarkdownKnowledgeIndex) -> None:
        self._config = config
        self._index = index
        # Merge default topics with brain-specific overrides.
        merged: Dict[str, List[str]] = {**DEFAULT_ACTION_TOPICS}
        for k, v in (config.action_topics or {}).items():
            merged[k] = list(v)
        self._action_topics = merged

    @property
    def index(self) -> MarkdownKnowledgeIndex:
        return self._index

    def build(
        self,
        *,
        request_id: Optional[str],
        action: str,
        inputs: Dict[str, Any],
        max_sections: Optional[int] = None,
    ) -> RequestContext:
        max_sections = max_sections or self._config.max_sections
        question = str(
            inputs.get("question") or inputs.get("query")
            or inputs.get("prompt") or inputs.get("objective") or ""
        ).strip()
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
        return RequestContext(
            brain_id=self._config.brain_id,
            request_id=request_id,
            action=action,
            question=question,
            topics=list(topics),
            focus_documents=list(focus_documents),
            sections=sections,
            supplementary=supplementary,
        )

    def _resolve_sections(
        self, *,
        action: str, question: str, topics: List[str],
        focus_documents: List[str], max_sections: int,
    ) -> List[KnowledgeSection]:
        allowed_docs = list(focus_documents) if focus_documents else None
        collected: List[KnowledgeSection] = []
        seen: set[str] = set()
        # 1. Direct question search.
        if question:
            for section, _ in self._index.search(
                question, limit=max_sections, document_keys=allowed_docs,
            ):
                if section.id not in seen:
                    seen.add(section.id)
                    collected.append(section)
        # 2. Topic-driven hydration.
        if len(collected) < max_sections:
            seed_topics: List[str] = list(topics) or self._action_topics.get(action, [])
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
            spec_key = _spec_key_of(self._index)
            if spec_key:
                for section in self._index.sections_of(spec_key)[:max_sections]:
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


def _spec_key_of(index: MarkdownKnowledgeIndex) -> Optional[str]:
    spec_doc = index.bundle.spec
    return spec_doc.key if spec_doc else None
