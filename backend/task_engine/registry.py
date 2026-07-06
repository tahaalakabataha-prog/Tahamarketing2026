"""
Task Registry.

A pure in-memory catalogue of Task Definitions. Adding a brand new
capability type (image / design / video / pdf / audio) is a matter of
registering a new definition here — no engine change required.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .contracts import (
    TaskCategory,
    TaskDefinition,
    TaskExecutionMode,
    TaskInput,
    TaskMetadata,
    TaskOutput,
    TaskPriority,
)


class TaskRegistry:
    def __init__(self) -> None:
        self._by_id: Dict[str, TaskDefinition] = {}
        self._by_intent: Dict[str, str] = {}

    # ── mutation ──
    def register(self, definition: TaskDefinition) -> TaskDefinition:
        if definition.id in self._by_id:
            raise ValueError(f"Task '{definition.id}' is already registered.")
        self._by_id[definition.id] = definition
        self._by_intent[definition.intent] = definition.id
        return definition

    def replace(self, definition: TaskDefinition) -> TaskDefinition:
        """Idempotent registration (safe to call at boot)."""
        self._by_id[definition.id] = definition
        self._by_intent[definition.intent] = definition.id
        return definition

    def unregister(self, task_id: str) -> None:
        definition = self._by_id.pop(task_id, None)
        if definition is not None:
            self._by_intent.pop(definition.intent, None)

    # ── query ──
    def list(self) -> List[TaskDefinition]:
        return list(self._by_id.values())

    def get(self, task_id: str) -> Optional[TaskDefinition]:
        return self._by_id.get(task_id)

    def resolve_by_intent(self, intent: str) -> Optional[TaskDefinition]:
        task_id = self._by_intent.get(intent)
        return self._by_id.get(task_id) if task_id else None

    def has(self, task_id: str) -> bool:
        return task_id in self._by_id


# ─────────────────────────────────────────────────────────────────────────────
# Pre-registered V1 Task set. These are DEFINITIONS ONLY — they do not
# change how any V1 endpoint executes today. They exist so that the future
# runtime can address every V1 capability as a Task.
# ─────────────────────────────────────────────────────────────────────────────
def _build_default_registry() -> TaskRegistry:
    registry = TaskRegistry()

    def std_meta(tag: str) -> TaskMetadata:
        return TaskMetadata(version="1.0", tags=[tag, "v1"], owner="task-engine")

    text_input = TaskInput(name="request_text", kind="string", required=True, description="طلب المستخدم الحر.")
    sector_input = TaskInput(name="sector", kind="string", required=False, description="قطاع النشاط.")
    business_size_input = TaskInput(name="business_size", kind="string", required=False, description="حجم النشاط.")
    needs_input = TaskInput(name="needs", kind="list", required=False, description="قائمة الاحتياجات.", default=[])
    constraints_input = TaskInput(name="constraints", kind="list", required=False, description="قيود.", default=[])

    # 1. customer_analysis
    registry.register(TaskDefinition(
        id="customer_analysis",
        name="تحليل العميل",
        category=TaskCategory.CUSTOMER,
        intent="customer_analyze",
        required_capabilities=["customer_intelligence"],
        required_inputs=[
            TaskInput(name="customer_description", kind="string", required=True, description="وصف العميل."),
            sector_input, business_size_input, needs_input,
        ],
        expected_outputs=[
            TaskOutput(name="customer_segment", kind="string", description="الشريحة المكتشفة."),
            TaskOutput(name="risk_level", kind="string", description="مستوى المخاطر."),
            TaskOutput(name="recommended_services", kind="list", description="الخدمات المقترحة."),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        priority=TaskPriority.NORMAL,
        confidence=80.0,
        metadata=std_meta("customer"),
    ))

    # 2. market_analysis
    registry.register(TaskDefinition(
        id="market_analysis",
        name="تحليل السوق",
        category=TaskCategory.MARKET,
        intent="market_analyze",
        required_capabilities=["market_intelligence"],
        required_inputs=[
            TaskInput(name="objective", kind="string", required=True, description="هدف التحليل."),
            sector_input, constraints_input,
        ],
        expected_outputs=[
            TaskOutput(name="recommended_decision", kind="string"),
            TaskOutput(name="opportunities", kind="list"),
            TaskOutput(name="threats", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        confidence=78.0,
        metadata=std_meta("market"),
    ))

    # 3. recommendation_generation
    registry.register(TaskDefinition(
        id="recommendation_generation",
        name="توليد توصية موحّدة",
        category=TaskCategory.RECOMMENDATION,
        intent="recommendation_generate",
        required_capabilities=[
            "customer_intelligence",
            "market_intelligence",
            "recommendation_intelligence",
        ],
        required_inputs=[text_input, sector_input, needs_input, constraints_input],
        expected_outputs=[
            TaskOutput(name="decision", kind="string"),
            TaskOutput(name="services", kind="list"),
            TaskOutput(name="campaign", kind="list"),
            TaskOutput(name="pricing", kind="list"),
            TaskOutput(name="next_actions", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        confidence=82.0,
        metadata=std_meta("recommendation"),
    ))

    # 4. growth_strategy
    registry.register(TaskDefinition(
        id="growth_strategy",
        name="خطة نمو موحّدة",
        category=TaskCategory.GROWTH,
        intent="growth_execute",
        required_capabilities=[
            "customer_intelligence",
            "market_intelligence",
            "recommendation_intelligence",
            "sales_intelligence",
            "campaign_intelligence",
            "content_intelligence",
            "growth_intelligence",
        ],
        required_inputs=[text_input, sector_input, needs_input, constraints_input],
        expected_outputs=[
            TaskOutput(name="growth_decision", kind="string"),
            TaskOutput(name="sales", kind="dict"),
            TaskOutput(name="campaign", kind="dict"),
            TaskOutput(name="content", kind="dict"),
            TaskOutput(name="unified_next_actions", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        priority=TaskPriority.HIGH,
        confidence=85.0,
        metadata=std_meta("growth"),
    ))

    # 5. content_generation
    registry.register(TaskDefinition(
        id="content_generation",
        name="خطة المحتوى",
        category=TaskCategory.CONTENT,
        intent="content_intelligence",
        required_capabilities=["content_intelligence"],
        required_inputs=[text_input, sector_input],
        expected_outputs=[
            TaskOutput(name="messaging_pillars", kind="list"),
            TaskOutput(name="hook_library", kind="list"),
            TaskOutput(name="content_plan", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        confidence=78.0,
        metadata=std_meta("content"),
    ))

    # 6. sales_analysis
    registry.register(TaskDefinition(
        id="sales_analysis",
        name="تحليل المبيعات",
        category=TaskCategory.SALES,
        intent="sales_intelligence",
        required_capabilities=["sales_intelligence"],
        required_inputs=[text_input, sector_input],
        expected_outputs=[
            TaskOutput(name="value_proposition", kind="list"),
            TaskOutput(name="sales_playbook", kind="list"),
            TaskOutput(name="pipeline_actions", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        confidence=78.0,
        metadata=std_meta("sales"),
    ))

    # 7. campaign_analysis
    registry.register(TaskDefinition(
        id="campaign_analysis",
        name="تحليل الحملة",
        category=TaskCategory.CAMPAIGN,
        intent="campaign_intelligence",
        required_capabilities=["campaign_intelligence"],
        required_inputs=[text_input, sector_input, needs_input],
        expected_outputs=[
            TaskOutput(name="campaign_angles", kind="list"),
            TaskOutput(name="channel_plan", kind="list"),
            TaskOutput(name="launch_sequence", kind="list"),
        ],
        execution_mode=TaskExecutionMode.SYNC,
        confidence=78.0,
        metadata=std_meta("campaign"),
    ))

    return registry


# Single shared instance at module load — safe because TaskRegistry has no
# request-scoped state.
default_task_registry: TaskRegistry = _build_default_registry()
