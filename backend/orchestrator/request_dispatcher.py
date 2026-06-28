from typing import List

from services.base_intelligence_service import BaseIntelligenceService

from .execution_context import ExecutionContext


class RequestDispatcher:
    def __init__(self, services: dict[str, BaseIntelligenceService]):
        self.services = services

    def dispatch(self, context: ExecutionContext) -> List[BaseIntelligenceService]:
        if context.execution_plan and context.execution_plan.steps:
            selected = []
            for step in context.execution_plan.steps:
                service = self.services.get(step.service_plugin_key)
                if service and service not in selected:
                    selected.append(service)
            ordered = sorted(selected, key=lambda service: getattr(service, "execution_order", 100))
            context.selected_services = [service.plugin_key or service.metadata.service_name for service in ordered]
            return ordered

        explicit_matches = [
            service
            for service in self.services.values()
            if context.operation in getattr(service, "supported_operations", {}) or context.api_path in getattr(service, "api_paths", [])
        ]
        selected = explicit_matches or [service for service in self.services.values() if service.can_handle(context)]
        ordered = sorted(selected, key=lambda service: getattr(service, "execution_order", 100))
        context.selected_services = [service.plugin_key or service.metadata.service_name for service in ordered]
        return ordered
