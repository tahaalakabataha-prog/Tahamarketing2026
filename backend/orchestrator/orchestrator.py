import importlib
import pkgutil
from typing import Any, Dict, List, Optional

from core_intelligence.engine import CoreIntelligenceEngine
from services.base_intelligence_service import BaseIntelligenceService

from .execution_context import ExecutionContext
from .request_dispatcher import RequestDispatcher
from .response_aggregator import ResponseAggregator


class MarketingOrchestrator:
    def __init__(self, core_engine: CoreIntelligenceEngine):
        self.core_engine = core_engine
        self._discover_service_plugins()
        self.services = self._build_services()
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
        context = ExecutionContext(api_path=api_path, operation=operation, payload=payload)
        service_results: List[Dict[str, Any]] = []

        for service in self.dispatcher.dispatch(context):
            service_key = service.plugin_key or service.metadata.service_name
            try:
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

    def catalog(self) -> Dict[str, Any]:
        return {
            "registered_services": {
                key: service.plugin_definition()
                for key, service in BaseIntelligenceService.registered_plugins().items()
            }
        }
