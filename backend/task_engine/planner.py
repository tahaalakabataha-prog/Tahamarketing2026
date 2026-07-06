"""
Task Planner.

Takes a TaskRequest, resolves the appropriate TaskDefinition (by explicit
task_id, then by intent, then by lightweight heuristic on request text), and
produces an ExecutionPlan.

The planner NEVER executes anything. It is a pure function of (request,
registry) — deterministic and easy to test.
"""
from __future__ import annotations

from typing import List, Optional
from uuid import uuid4

from .contracts import (
    ExecutionPlan,
    ExecutionStep,
    TaskDefinition,
    TaskRequest,
)
from .registry import TaskRegistry


# Lightweight, dependency-free heuristic used only when neither task_id nor
# intent are provided. Deliberately conservative — falls back to the widest
# ("growth_strategy") task.
_KEYWORDS = [
    ("growth_strategy", ["نمو", "خطة", "توسع", "growth"]),
    ("recommendation_generation", ["توصية", "توصيات", "قرار", "recommend"]),
    ("customer_analysis", ["عميل", "شريحة", "customer"]),
    ("market_analysis", ["سوق", "منافس", "فرص", "market"]),
    ("content_generation", ["محتوى", "منشور", "content"]),
    ("sales_analysis", ["مبيعات", "صفقة", "sales"]),
    ("campaign_analysis", ["حملة", "قنوات", "campaign"]),
]


class TaskPlanner:
    def __init__(self, registry: TaskRegistry) -> None:
        self.registry = registry

    def resolve(self, request: TaskRequest) -> TaskDefinition:
        # 1. Explicit id
        if request.task_id:
            definition = self.registry.get(request.task_id)
            if definition is None:
                raise ValueError(f"Task '{request.task_id}' is not registered.")
            return definition
        # 2. Explicit intent
        if request.intent:
            definition = self.registry.resolve_by_intent(request.intent)
            if definition is not None:
                return definition
        # 3. Heuristic on request_text
        text = str(request.input.get("request_text") or request.input.get("objective") or "").lower()
        if text:
            for task_id, keywords in _KEYWORDS:
                if any(keyword in text for keyword in keywords):
                    definition = self.registry.get(task_id)
                    if definition is not None:
                        return definition
        # 4. Safe default — the widest task type.
        default = self.registry.get("growth_strategy")
        if default is None:
            raise ValueError("Task Registry is empty — cannot plan.")
        return default

    def plan(self, request: TaskRequest, definition: Optional[TaskDefinition] = None) -> ExecutionPlan:
        target = definition or self.resolve(request)
        reasoning: List[str] = [
            f"اختيار Task '{target.id}' بناءً على "
            + ("task_id صريح" if request.task_id else "intent" if request.intent else "استدلال نصي"),
            f"عدد القدرات المطلوبة: {len(target.required_capabilities)}",
        ]
        steps = [
            ExecutionStep(
                order=index + 1,
                capability_id=capability_id,
                description=f"تنفيذ القدرة {capability_id}",
                depends_on=target.required_capabilities[:index],
            )
            for index, capability_id in enumerate(target.required_capabilities)
        ]
        return ExecutionPlan(
            run_id=uuid4().hex,
            task_id=target.id,
            intent=target.intent,
            steps=steps,
            reasoning=reasoning,
            estimated_confidence=target.confidence,
        )
