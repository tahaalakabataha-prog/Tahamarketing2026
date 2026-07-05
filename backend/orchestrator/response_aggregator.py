from typing import Any, Dict, List

from .execution_context import ExecutionContext


class ResponseAggregator:
    def aggregate(self, context: ExecutionContext, service_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        services_payload: Dict[str, Any] = {}
        metadata: Dict[str, Any] = {}

        for item in service_results:
            service_key = item["service_key"]
            services_payload[service_key] = item["result"]
            metadata[service_key] = item["service_metadata"]

        primary_result = service_results[-1]["result"] if service_results else {}
        if isinstance(primary_result, dict) and context.shared_state.get("business_process"):
            primary_result = {
                **primary_result,
                "business_process": context.shared_state["business_process"],
            }
        return {
            "context_id": context.context_id,
            "operation": context.operation,
            "api_path": context.api_path,
            "selected_services": context.selected_services,
            "executed_services": context.executed_services,
            "shared_context": {
                "shared_knowledge": context.shared_knowledge,
                "execution_plan": context.execution_plan.model_dump() if context.execution_plan and hasattr(context.execution_plan, "model_dump") else {},
                **context.shared_state,
            },
            "services": services_payload,
            "service_metadata": metadata,
            "primary_result": primary_result,
            "errors": context.errors,
        }
