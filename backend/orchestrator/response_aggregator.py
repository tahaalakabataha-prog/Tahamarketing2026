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
        return {
            "context_id": context.context_id,
            "operation": context.operation,
            "api_path": context.api_path,
            "selected_services": context.selected_services,
            "executed_services": context.executed_services,
            "shared_context": {
                "shared_knowledge": context.shared_knowledge,
                **context.shared_state,
            },
            "services": services_payload,
            "service_metadata": metadata,
            "primary_result": primary_result,
            "errors": context.errors,
        }
