import importlib
import pkgutil
from typing import Any, Dict, List, Optional

from business_process.process_builder import ProcessBuilder
from business_process.process_executor import ProcessExecutor
from business_process.process_registry import ProcessRegistry
from business_process.process_models import ProcessStateView
from business_process.process_state_repository import InMemoryProcessStateRepository, ProcessStateRepository
from core_intelligence.engine import CoreIntelligenceEngine
from services.base_intelligence_service import BaseIntelligenceService
from task_engine import TaskEngine
from task_engine.integrations import TaskEngineIntegrationBridge
from task_intelligence.capability_mapper import CapabilityMapper
from task_intelligence.execution_plan import ExecutionPlan
from task_intelligence.execution_planner import ExecutionPlanner
from task_intelligence.intent_detector import IntentDetector
from task_intelligence.task_classifier import TaskClassifier

from .execution_context import ExecutionContext
from .request_dispatcher import RequestDispatcher
from .response_aggregator import ResponseAggregator


class MarketingOrchestrator:
    def __init__(
        self,
        core_engine: CoreIntelligenceEngine,
        process_state_repository: ProcessStateRepository | None = None,
        task_engine: TaskEngine | None = None,
    ):
        self.core_engine = core_engine
        self._discover_service_plugins()
        self.services = self._build_services()
        self.capability_mapper = CapabilityMapper()
        self.task_classifier = TaskClassifier(IntentDetector())
        self.execution_planner = ExecutionPlanner(self.capability_mapper)
        self.process_registry = ProcessRegistry()
        self.process_builder = ProcessBuilder(self.process_registry)
        self.process_executor = ProcessExecutor()
        self.process_state_repository = process_state_repository or InMemoryProcessStateRepository()
        self.dispatcher = RequestDispatcher(self.services)
        self.aggregator = ResponseAggregator()
        # Optional V2 Task Engine observer bridge. Default None keeps V1 behaviour
        # bit-for-bit; when supplied, every orchestration is projected into the
        # shared engine ledger — no API/response change.
        self.task_engine = task_engine
        self.task_engine_bridge = TaskEngineIntegrationBridge(engine=task_engine)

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
        process_definition = self.process_builder.build_for_plan(execution_plan)
        ordered_steps = []
        if process_definition:
            execution_plan.process_id = process_definition.process_id
        context = ExecutionContext(api_path=api_path, operation=operation, payload=payload, execution_plan=execution_plan)
        if process_definition:
            ordered_steps = self.process_executor.build_process_steps(process_definition, context.execution_plan.steps)
            context.process_context = self.process_executor.create_context(
                process_definition=process_definition,
                ordered_steps=ordered_steps,
                api_path=api_path,
                operation=operation,
                context_id=context.context_id,
            )
        service_results: List[Dict[str, Any]] = []

        services_to_run = self.dispatcher.dispatch(context)
        if context.process_context:
            step_service_keys = [step.service_plugin_key for step in ordered_steps]
            services_to_run = [service for service in services_to_run if (service.plugin_key or service.metadata.service_name) in step_service_keys]

        for service in services_to_run:
            service_key = service.plugin_key or service.metadata.service_name
            try:
                step = self._step_for_service(context.execution_plan, service_key)
                if step:
                    context.operation = step.operation
                if context.process_context and step:
                    context.process_context.mark_step_running(step.capability_id)
                result = service.execute_from_context(context)
                context.executed_services.append(service_key)
                context.merge_shared_context(result.get("shared_context", {}))
                context.shared_state.setdefault("service_results", {})[service_key] = result.get("result", {})
                service_results.append(result)
                if context.process_context and step:
                    context.process_context.mark_completed(step.capability_id, result)
            except Exception as error:
                context.add_error(service_key, error)
                if context.process_context and step:
                    context.process_context.mark_failed(step.capability_id, str(error))
                raise

        if context.process_context:
            context.process_context.finalize()
            run_record = context.process_context.to_record(
                executed_services=context.executed_services,
                errors=context.errors,
            )
            self.process_state_repository.save_run(run_record)
            context.shared_state["business_process"] = {
                "process_id": run_record.process_id,
                "run_id": run_record.run_id,
                "name": run_record.name,
                "state": run_record.state,
                "completed_capabilities": run_record.completed_capabilities,
                "failed_capabilities": run_record.failed_capabilities,
                "execution_sequence": run_record.execution_sequence,
            }
            # Fire-and-forget V2 Task Engine observation of this process run.
            # Guarded: no engine → no-op; any exception → swallowed.
            try:
                self.task_engine_bridge.observe_process_run(run_record)
            except Exception:  # noqa: BLE001 — defensive by contract
                pass
        else:
            # Even without a business process we still expose the classification /
            # execution plan into the V2 engine — fire-and-forget.
            try:
                self.task_engine_bridge.observe_orchestration(
                    classification=classification,
                    execution_plan=context.execution_plan,
                    payload=payload,
                )
            except Exception:  # noqa: BLE001 — defensive by contract
                pass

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

    def list_process_states(self) -> List[ProcessStateView]:
        views: List[ProcessStateView] = []
        for process in self.process_registry.list_processes():
            latest_run = self.process_state_repository.get_latest_run(process.process_id)
            views.append(
                ProcessStateView(
                    process_id=process.process_id,
                    name=process.name,
                    description=process.description,
                    required_capabilities=process.required_capabilities,
                    execution_sequence=process.execution_sequence,
                    current_state=latest_run.state if latest_run else "idle",
                    last_run=latest_run,
                )
            )
        return views

    def process_overview(self) -> Dict[str, Any]:
        process_states = self.list_process_states()
        status_counts = {"idle": 0, "running": 0, "completed": 0, "failed": 0}
        for item in process_states:
            status_counts[item.current_state] = status_counts.get(item.current_state, 0) + 1
        return {
            "total_processes": len(process_states),
            "status_counts": status_counts,
            "processes": [item.model_dump() for item in process_states],
        }

    def knowledge_sync_state(self) -> Dict[str, Any]:
        catalog = self.core_engine.catalog()
        return {
            "knowledge_files": catalog.get("knowledge_files", []),
            "registered_services": list(self.services.keys()),
            "capabilities": [item.capability_id for item in self.capability_mapper.list_capabilities()],
            "processes": [item.process_id for item in self.process_registry.list_processes()],
        }
