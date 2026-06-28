from typing import List, Set

from .capability_mapper import CapabilityMapper
from .execution_plan import ExecutionPlan, ExecutionPlanStep
from .task_models import TaskClassification


class ExecutionPlanner:
    def __init__(self, capability_mapper: CapabilityMapper):
        self.capability_mapper = capability_mapper

    def build_plan(self, classification: TaskClassification) -> ExecutionPlan:
        direct_capabilities = self.capability_mapper.get_for_intent(classification.primary_intent)
        expanded_capabilities = self._expand_dependencies([item.capability_id for item in direct_capabilities])
        steps: List[ExecutionPlanStep] = []

        for capability_id in expanded_capabilities:
            capability = self.capability_mapper.get_by_id(capability_id)
            if not capability:
                continue
            steps.append(
                ExecutionPlanStep(
                    step_id=f"step-{capability.execution_order}-{capability.capability_id}",
                    capability_id=capability.capability_id,
                    service_plugin_key=capability.service_plugin_key,
                    operation=capability.default_operation,
                    order=capability.execution_order,
                    priority=self._priority_for_capability(capability.capability_id, classification.primary_intent),
                    dependencies=capability.dependencies,
                    use_rule_engine=capability.use_rule_engine,
                    use_reasoning_engine=capability.use_reasoning_engine,
                    use_local_ai=capability.use_local_ai,
                    use_cloud_ai=capability.use_cloud_ai,
                    metadata={
                        "task_type": classification.task_type,
                        "intent": classification.primary_intent,
                    },
                )
            )

        steps.sort(key=lambda item: item.order)
        return ExecutionPlan(
            task_type=classification.task_type,
            primary_intent=classification.primary_intent,
            required_capabilities=[step.capability_id for step in steps],
            steps=steps,
            detected_entities=classification.detected_entities,
            reasoning=classification.reasoning + ["تم بناء الخطة اعتمادًا على Registry القدرات والاعتماديات المرتبطة بها"],
            use_rule_engine=any(step.use_rule_engine for step in steps),
            use_reasoning_engine=any(step.use_reasoning_engine for step in steps),
            use_local_ai=any(step.use_local_ai for step in steps),
            use_cloud_ai=any(step.use_cloud_ai for step in steps),
        )

    def _expand_dependencies(self, capability_ids: List[str]) -> List[str]:
        ordered: List[str] = []
        visited: Set[str] = set()

        def visit(capability_id: str) -> None:
            if capability_id in visited:
                return
            visited.add(capability_id)
            capability = self.capability_mapper.get_by_id(capability_id)
            if not capability:
                return
            for dependency in capability.dependencies:
                visit(dependency)
            ordered.append(capability_id)

        for capability_id in capability_ids:
            visit(capability_id)
        return ordered

    def _priority_for_capability(self, capability_id: str, intent: str) -> str:
        if capability_id.startswith("recommendation") and intent.startswith("recommendation"):
            return "High"
        if capability_id.startswith("market") and intent.startswith("market"):
            return "High"
        if capability_id.startswith("customer") and intent.startswith("customer"):
            return "High"
        return "Medium"
