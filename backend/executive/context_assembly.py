"""
Executive Intelligence — Context Assembly.

Given the raw request + analyses, assemble a rich, structured context
that every brain receives as its `context` payload. The assembly is
deterministic; brains layer their own AI-side context on top.

If the AI Runtime is importable, we also expose long-term memory
snippets by scope; otherwise the assembly falls back to a purely local
representation.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .contracts import (
    AnalyzedGoal,
    AnalyzedTask,
    ExecutiveRequest,
    RiskAssessment,
)


class ContextAssembly:
    def __init__(self) -> None:
        self._memory = None
        try:
            from ai_runtime import MemoryContext  # local import
            self._memory = MemoryContext()
        except Exception:  # noqa: BLE001 — AI runtime is optional
            self._memory = None

    def assemble(
        self,
        request: ExecutiveRequest,
        task: AnalyzedTask,
        goal: AnalyzedGoal,
        risk: RiskAssessment,
        *,
        prior_step_outputs: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        prior = list(prior_step_outputs or [])
        context: Dict[str, Any] = {
            "request": {
                "request_id": request.request_id,
                "objective": request.objective,
                "constraints": list(request.constraints),
                "context": dict(request.context),
                "correlation_id": request.correlation_id,
                "session_id": request.session_id,
                "conversation_id": request.conversation_id,
                "metadata": dict(request.metadata),
            },
            "task": task.model_dump(),
            "goal": goal.model_dump(),
            "risk": risk.model_dump(),
            "prior_step_outputs": prior,
        }

        # Optional memory injection.
        if self._memory is not None:
            scope = self._memory_scope(request)
            try:
                items = self._memory.search(scope=scope, limit=10)
                if items:
                    context["memory"] = [
                        {"key": item.key, "value": item.value, "tags": item.tags}
                        for item in items
                    ]
            except Exception:  # noqa: BLE001
                pass
        return context

    def _memory_scope(self, request: ExecutiveRequest) -> str:
        session = request.session_id or "default"
        return f"executive:session:{session}"

    def snapshot_learning(
        self, request: ExecutiveRequest, key: str, value: Any, *, tags: Optional[List[str]] = None,
    ) -> None:
        """Persist an executive-level datum for future runs. Best effort."""
        if self._memory is None:
            return
        try:
            self._memory.put(self._memory_scope(request), key, value, tags=list(tags or []))
        except Exception:  # noqa: BLE001
            pass
