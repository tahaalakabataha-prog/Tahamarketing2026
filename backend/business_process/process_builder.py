from .process_models import ProcessDefinition
from .process_registry import ProcessRegistry
from task_intelligence.execution_plan import ExecutionPlan


class ProcessBuilder:
    def __init__(self, registry: ProcessRegistry):
        self.registry = registry

    def build_for_plan(self, execution_plan: ExecutionPlan) -> ProcessDefinition | None:
        if len(execution_plan.required_capabilities) <= 1:
            return None

        required = set(execution_plan.required_capabilities)
        matches = []
        for process in self.registry.list_processes():
            if required == set(process.required_capabilities):
                matches.append(process)
        if matches:
            return sorted(matches, key=lambda item: len(item.execution_sequence), reverse=True)[0]

        return None
