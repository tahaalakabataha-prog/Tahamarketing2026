"""
Executive Orchestrator — Brain Selector.

Given an analysed task (category + intent + keywords) and the set of
brains currently registered in the framework, decides which subset
should participate. Uses the same rule-based signals Executive already
computes plus per-brain keyword overlap — no LLM call.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from brain_framework.manager import BrainManager
from brain_framework.contracts import BrainPriorityTier
from executive.contracts import AnalyzedTask, TaskCategory

from .contracts import BrainSelection


# ── category → default brain shortlist ────────────────────────────────────
# We don't hard-code exact brain ids; we express preferences and the
# selector matches them against currently-registered brain metadata.
CATEGORY_PREFERENCES: Dict[TaskCategory, List[str]] = {
    TaskCategory.ANALYSIS: ["market_brain", "customer_brain", "company_brain"],
    TaskCategory.STRATEGY: ["executive_brain", "market_brain", "customer_brain",
                            "content_brain", "sales_brain"],
    TaskCategory.CONTENT: ["content_brain", "customer_brain", "company_brain"],
    TaskCategory.CAMPAIGN: ["sales_brain", "content_brain", "customer_brain",
                            "market_brain"],
    TaskCategory.CREATIVE: ["content_brain", "company_brain"],
    TaskCategory.OPERATIONS: ["production_brain", "company_brain"],
    TaskCategory.RESEARCH: ["market_brain", "customer_brain"],
    TaskCategory.ADVISORY: ["executive_brain", "company_brain", "sales_brain",
                            "market_brain"],
    TaskCategory.UNKNOWN: ["company_brain", "executive_brain"],
}


@dataclass
class SelectorConfig:
    max_brains: int = 5
    min_score: float = 0.0     # allow low-scoring brains if category prefers them
    include_priorities: Tuple[BrainPriorityTier, ...] = (
        BrainPriorityTier.P0, BrainPriorityTier.P1, BrainPriorityTier.P2,
    )


class BrainSelector:
    """Deterministic, rule-based brain shortlisting."""

    def __init__(self, manager: BrainManager, *, config: Optional[SelectorConfig] = None) -> None:
        self._manager = manager
        self._config = config or SelectorConfig()

    def select(
        self,
        task: AnalyzedTask,
        *,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        max_brains: Optional[int] = None,
    ) -> List[BrainSelection]:
        ceiling = max_brains or self._config.max_brains
        force_include = set(include or [])
        force_exclude = set(exclude or [])
        available = self._manager.registry.list_ids()
        preferred = CATEGORY_PREFERENCES.get(task.category, [])
        query_tokens = _query_tokens(task.normalized_objective, task.keywords)

        selections: List[BrainSelection] = []
        for brain_id in available:
            if brain_id in force_exclude:
                selections.append(BrainSelection(
                    brain_id=brain_id, included=False, score=0.0,
                    reasons=["force_exclude"]))
                continue
            spec = self._manager.registry.spec_of(brain_id)
            if spec is None:
                continue
            if spec.priority not in self._config.include_priorities:
                selections.append(BrainSelection(
                    brain_id=brain_id, included=False, score=0.0,
                    reasons=[f"priority {spec.priority.value} outside include set"]))
                continue

            score, reasons = self._score_brain(
                brain_id=brain_id,
                spec_metadata_keywords=list(spec.metadata.keywords),
                specialty=spec.metadata.specialty,
                query_tokens=query_tokens,
                preferred=preferred,
            )
            included = (
                brain_id in force_include
                or score >= self._config.min_score
                and (score > 0.0 or brain_id in preferred)
            )
            if brain_id in force_include:
                reasons.insert(0, "force_include")
            selections.append(BrainSelection(
                brain_id=brain_id, included=included, score=round(score, 4),
                reasons=reasons,
            ))

        # Rank included first, then by score desc, then preferred order,
        # then priority, then id for stability.
        pref_index = {b: i for i, b in enumerate(preferred)}
        selections.sort(
            key=lambda s: (
                not s.included,
                -s.score,
                pref_index.get(s.brain_id, 10_000),
                s.brain_id,
            )
        )
        # Enforce ceiling on included brains (mark the overflow as excluded).
        included_count = 0
        capped: List[BrainSelection] = []
        for sel in selections:
            if sel.included:
                included_count += 1
                if included_count > ceiling:
                    capped.append(sel.model_copy(update={
                        "included": False,
                        "reasons": sel.reasons + [f"ceiling {ceiling} exceeded"],
                    }))
                    continue
            capped.append(sel)
        return capped

    # ── scoring ──
    def _score_brain(
        self, *, brain_id: str, spec_metadata_keywords: List[str],
        specialty: str, query_tokens: List[str], preferred: List[str],
    ) -> Tuple[float, List[str]]:
        reasons: List[str] = []
        base = 0.0
        # Category preference boost.
        if brain_id in preferred:
            boost = 0.5 - (0.05 * preferred.index(brain_id))
            base += max(0.05, boost)
            reasons.append(f"category_preference={preferred.index(brain_id)}")
        # Keyword overlap between task and brain metadata.
        haystack = _tokens(" ".join(spec_metadata_keywords) + " " + (specialty or ""))
        if haystack and query_tokens:
            overlap = sum(1 for t in query_tokens if t in haystack)
            if overlap:
                delta = min(0.5, overlap * 0.1)
                base += delta
                reasons.append(f"keyword_overlap={overlap}")
        return base, reasons


# ── helpers ────────────────────────────────────────────────────────────────
_TOKEN_RE = re.compile(r"[A-Za-z\u0600-\u06FF0-9]{2,}", re.UNICODE)


def _tokens(text: str) -> List[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text or "")]


def _query_tokens(objective: str, keywords: Iterable[str]) -> List[str]:
    seen: set = set()
    out: List[str] = []
    for token in _tokens(objective) + [str(k).lower() for k in (keywords or [])]:
        if token not in seen:
            seen.add(token)
            out.append(token)
    return out
