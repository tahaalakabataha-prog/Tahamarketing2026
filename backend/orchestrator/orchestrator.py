import importlib
import pkgutil
from typing import Any, Dict, List, Optional

from core_intelligence.engine import CoreIntelligenceEngine
from services.base_intelligence_service import BaseIntelligenceService
from task_intelligence.capability_mapper import CapabilityMapper
from task_intelligence.execution_plan import ExecutionPlan
from task_intelligence.execution_planner import ExecutionPlanner
from task_intelligence.intent_detector import IntentDetector
from task_intelligence.task_classifier import TaskClassifier

from .execution_context import ExecutionContext
from .request_dispatcher import RequestDispatcher
from .response_aggregator import ResponseAggregator


class MarketingOrchestrator:
    def __init__(self, core_engine: CoreIntelligenceEngine):
        self.core_engine = core_engine
        self._discover_service_plugins()
        self.services = self._build_services()
        self.capability_mapper = CapabilityMapper()
        self.task_classifier = TaskClassifier(IntentDetector())
        self.execution_planner = ExecutionPlanner(self.capability_mapper)
        self.dispatcher = RequestDispatcher(self.services)
        self.aggregator = ResponseAggregator()

    def _discover_service_plugins(self) -> None:
        import services

        for module_info in pkgutil.iter_modules(services.__path__):
            module_name = module_info.name
            if module_name.startswith("__") or module_name in {"base_intelligence_service"}:
                continue
            importlib.import_module(f"services.{module_name}")

    def _build_services(self) -> Dict[str, BaseIntelligenceService]:
        services: Dict[str, BaseIntelligenceService] = {}
        for plugin_key, service_class in BaseIntelligenceService.registered_plugins().items():
            services[plugin_key] = service_class(self.core_engine)
        return services

    def execute(self, api_path: str, operation: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        capability_hints = [step.capability_id for step in self._capability_hints_from_operation(operation)]
        classification = self.task_classifier.classify(payload=payload, capability_hints=capability_hints)
        execution_plan = self.execution_planner.build_plan(classification)
        context = ExecutionContext(api_path=api_path, operation=operation, payload=payload, execution_plan=execution_plan)
        service_results: List[Dict[str, Any]] = []

        for service in self.dispatcher.dispatch(context):
            service_key = service.plugin_key or service.metadata.service_name
            try:
                step = self._step_for_service(context.execution_plan, service_key)
                if step:
                    context.operation = step.operation
                result = service.execute_from_context(context)
                context.executed_services.append(service_key)
                context.merge_shared_context(result.get("shared_context", {}))
                service_results.append(result)
            except Exception as error:
                context.add_error(service_key, error)
                raise

        return self.aggregator.aggregate(context, service_results)

    def execute_primary(self, api_path: str, operation: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        orchestrated = self.execute(api_path=api_path, operation=operation, payload=payload)
        return orchestrated.get("primary_result", {})

    def _capability_hints_from_operation(self, operation: str) -> List[Any]:
        matches = []
        for capability in self.capability_mapper.list_capabilities():
            if capability.default_operation == operation:
                matches.append(capability)
        return matches

    def _step_for_service(self, execution_plan: ExecutionPlan | None, service_key: str):
        if not execution_plan:
            return None
        for step in execution_plan.steps:
            if step.service_plugin_key == service_key:
                return step
        return None

    def catalog(self) -> Dict[str, Any]:
        return {
            "registered_services": {
                key: service.plugin_definition()
                for key, service in BaseIntelligenceService.registered_plugins().items()
            }
        }
