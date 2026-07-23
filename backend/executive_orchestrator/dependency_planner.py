"""
Executive Orchestrator — Dependency Planner.

Turns a flat list of selected brain ids into an ordered list of
`ExecutionWave`s. Brains inside the same wave run in parallel; each
wave waits for the previous one to complete.

Dependencies are expressed as a directed graph:
    depends_on[brain_id] = [prerequisite_brain_ids]

The planner performs a topological grouping — every brain whose
prerequisites are all satisfied lands in the current wave. Cycles
would collapse to a single sequential wave with a note.

Only the brains present in the input list are considered; edges to
missing brains are silently ignored so plans remain robust as the
set of registered brains evolves.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .contracts import ExecutionWave


# Default multi-brain dependency graph — declared at framework level,
# not per-brain. Executive is a synthesiser and always runs last when
# selected.
DEFAULT_DEPENDENCIES: Dict[str, List[str]] = {
    "company_brain":     [],
    "customer_brain":    [],
    "market_brain":      [],
    "content_brain":     ["company_brain", "customer_brain", "market_brain"],
    "sales_brain":       ["company_brain", "customer_brain", "market_brain"],
    "production_brain":  ["company_brain"],
    "executive_brain":   ["company_brain", "customer_brain", "market_brain",
                          "content_brain", "sales_brain", "production_brain"],
    "framework_null_brain": [],
}


class DependencyPlanner:
    """Groups brains into parallel-executable waves."""

    def __init__(self, dependencies: Optional[Dict[str, List[str]]] = None) -> None:
        self._deps = {k: list(v) for k, v in (dependencies or DEFAULT_DEPENDENCIES).items()}

    def plan(self, brain_ids: Sequence[str], *,
             force_sequential: bool = False) -> List[ExecutionWave]:
        selected = list(dict.fromkeys(brain_ids))  # dedupe, preserve order
        if not selected:
            return []
        if force_sequential:
            return [
                ExecutionWave(index=i, brain_ids=[bid], parallel=False,
                              reasons=["force_sequential"])
                for i, bid in enumerate(selected)
            ]
        selected_set = set(selected)
        # Build filtered dep list (edges pointing to unselected brains
        # are dropped so the wave plan reflects the actual run set).
        deps: Dict[str, List[str]] = {
            bid: [d for d in self._deps.get(bid, []) if d in selected_set]
            for bid in selected
        }
        remaining = set(selected)
        waves: List[ExecutionWave] = []
        wave_index = 0
        while remaining:
            ready = [b for b in selected
                     if b in remaining and all(d not in remaining for d in deps[b])]
            if not ready:
                # Cycle — collapse the rest into a final sequential wave.
                stuck = [b for b in selected if b in remaining]
                waves.append(ExecutionWave(
                    index=wave_index, brain_ids=stuck, parallel=False,
                    reasons=["cycle_detected — running sequentially"]))
                break
            reasons: List[str] = []
            if len(ready) > 1:
                reasons.append(f"{len(ready)} independent brains → parallel")
            else:
                reasons.append("single brain in wave")
            waves.append(ExecutionWave(
                index=wave_index, brain_ids=ready,
                parallel=len(ready) > 1, reasons=reasons,
            ))
            remaining.difference_update(ready)
            wave_index += 1
        return waves

    def dependencies_for(self, brain_id: str,
                         within: Optional[Sequence[str]] = None) -> List[str]:
        raw = list(self._deps.get(brain_id, []))
        if within is not None:
            within_set = set(within)
            return [d for d in raw if d in within_set]
        return raw
