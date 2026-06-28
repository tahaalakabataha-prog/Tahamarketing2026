from typing import Dict, List

from .process_context import ProcessContext
from .process_models import ProcessDefinition
from task_intelligence.execution_plan import ExecutionPlanStep


class ProcessExecutor:
    def build_process_steps(self, process_definition: ProcessDefinition, available_steps: List[ExecutionPlanStep]) -> List[ExecutionPlanStep]:
        step_map: Dict[str, ExecutionPlanStep] = {step.capability_id: step for step in available_steps}
        ordered_steps: List[ExecutionPlanStep] = []
        for capability_id in process_definition.execution_sequence:
            step = step_map.get(capability_id)
            if step:
                ordered_steps.append(step)
        return ordered_steps

    def create_context(self, process_definition: ProcessDefinition) -> ProcessContext:
        context = ProcessContext(process_definition=process_definition)
        context.mark_running()
        return context
