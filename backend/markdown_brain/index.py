"""
Markdown-Driven Brain — Knowledge Index.

Generic, brain-agnostic version of the section index. Splits every
loaded markdown document into `KnowledgeSection`s and provides a
keyword search that works in both Arabic and Latin scripts.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .loader import KnowledgeBundle, LoadedDocument


# ── heading detection ──────────────────────────────────────────────────────
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_NUM_HEADING_RE = re.compile(r"^\s*(\d+(?:\.\d+){0,3})\s+([^\n]+)\s*$")
_SEPARATOR_RE = re.compile(r"^\s*-{3,}\s*$")
_TOKEN_RE = re.compile(r"[A-Za-z\u0600-\u06FF0-9]+", re.UNICODE)


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u200f", "").replace("\u200e", "")
    text = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", text)
    return text.strip()


def _tokenise(text: str) -> List[str]:
    return [t.lower() for t in _TOKEN_RE.findall(_normalise(text))]


@dataclass
class KnowledgeSection:
    """A single indexed section of a document."""
    id: str
    document_key: str
    document_filename: str
    heading_path: List[str] = field(default_factory=list)
    title: str = ""
    text: str = ""
    keywords: List[str] = field(default_factory=list)

    def snippet(self, *, max_chars: int = 320) -> str:
        body = self.text.strip()
        if len(body) <= max_chars:
            return body
        return body[: max_chars - 1].rstrip() + "…"

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "document_key": self.document_key,
            "document_filename": self.document_filename,
            "heading_path": list(self.heading_path),
            "title": self.title,
            "text_length": len(self.text),
            "snippet": self.snippet(),
        }


class MarkdownKnowledgeIndex:
    """
    In-memory keyword index over a `KnowledgeBundle`.

    A `priority_boost` map can be supplied to bias search toward
    specific documents (e.g. a brain's own spec beats supporting docs).
    """

    def __init__(
        self,
        bundle: KnowledgeBundle,
        *,
        priority_boost: Optional[Dict[str, float]] = None,
    ) -> None:
        self._bundle = bundle
        self._priority_boost = dict(priority_boost or {})
        self._sections: List[KnowledgeSection] = []
        self._by_document: Dict[str, List[KnowledgeSection]] = {}
        self._build()

    def _build(self) -> None:
        for doc in self._bundle.all_documents:
            for section in _parse_sections(doc):
                self._sections.append(section)
                self._by_document.setdefault(doc.key, []).append(section)

    # ── introspection ──
    @property
    def bundle(self) -> KnowledgeBundle:
        return self._bundle

    @property
    def sections(self) -> List[KnowledgeSection]:
        return list(self._sections)

    def size(self) -> int:
        return len(self._sections)

    def documents(self) -> List[str]:
        return sorted(self._by_document.keys())

    def sections_of(self, document_key: str) -> List[KnowledgeSection]:
        return list(self._by_document.get(document_key, []))

    def get(self, section_id: str) -> Optional[KnowledgeSection]:
        for s in self._sections:
            if s.id == section_id:
                return s
        return None

    # ── search ──
    def search(
        self,
        query: str,
        *,
        limit: int = 8,
        document_keys: Optional[Iterable[str]] = None,
    ) -> List[Tuple[KnowledgeSection, float]]:
        tokens = _tokenise(query)
        if not tokens:
            return []
        allowed = set(document_keys) if document_keys else None
        scored: List[Tuple[KnowledgeSection, float]] = []
        for section in self._sections:
            if allowed and section.document_key not in allowed:
                continue
            score = self._score(section, tokens)
            if score > 0.0:
                scored.append((section, score))
        scored.sort(key=lambda t: (-t[1], t[0].document_key, t[0].id))
        return scored[: max(1, limit)]

    def top_sections_for_topics(
        self,
        topics: Iterable[str],
        *,
        per_topic: int = 2,
        overall_limit: int = 6,
    ) -> List[KnowledgeSection]:
        collected: List[KnowledgeSection] = []
        seen: set[str] = set()
        for topic in topics:
            for section, _ in self.search(topic, limit=per_topic):
                if section.id in seen:
                    continue
                seen.add(section.id)
                collected.append(section)
                if len(collected) >= overall_limit:
                    return collected
        return collected

    # ── scoring ──
    def _score(self, section: KnowledgeSection, query_tokens: List[str]) -> float:
        if not query_tokens:
            return 0.0
        haystack = section.keywords
        title_tokens = _tokenise(section.title)
        match_count = 0
        title_hits = 0
        for token in query_tokens:
            if token in haystack:
                match_count += 1
            if token in title_tokens:
                title_hits += 1
        if match_count == 0 and title_hits == 0:
            return 0.0
        base = match_count / max(1, len(query_tokens))
        title_bonus = 0.25 * (title_hits / max(1, len(query_tokens)))
        doc_boost = self._priority_boost.get(section.document_key, 0.0)
        return round(base + title_bonus + doc_boost, 4)


# ── internals ─────────────────────────────────────────────────────────────
def _parse_sections(document: LoadedDocument) -> List[KnowledgeSection]:
    lines = (document.content or "").splitlines()
    sections: List[KnowledgeSection] = []
    heading_stack: List[str] = []
    current_title = "preamble"
    current_body: List[str] = []
    section_counter = 0

    def _flush() -> None:
        nonlocal section_counter, current_body
        text = "\n".join(current_body).strip()
        if not text and current_title == "preamble":
            current_body = []
            return
        section_counter += 1
        section_id = f"{document.key}#{section_counter:03d}"
        sections.append(KnowledgeSection(
            id=section_id,
            document_key=document.key,
            document_filename=document.filename,
            heading_path=list(heading_stack) or [current_title],
            title=current_title,
            text=text,
            keywords=_tokenise(f"{current_title} {text}"),
        ))
        current_body = []

    for raw_line in lines:
        line = raw_line.rstrip()
        heading_match = _MD_HEADING_RE.match(line)
        if heading_match:
            _flush()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            heading_stack = heading_stack[: max(0, level - 1)] + [title]
            current_title = title
            continue
        num_match = _NUM_HEADING_RE.match(line)
        if num_match and not line.lstrip().startswith("-"):
            _flush()
            title = f"{num_match.group(1)} {num_match.group(2)}".strip()
            heading_stack = (heading_stack[:1] + [title]) if heading_stack else [title]
            current_title = title
            continue
        if _SEPARATOR_RE.match(line):
            _flush()
            continue
        current_body.append(line)
    _flush()
    return sections
