from dataclasses import dataclass, field
from typing import Any, Dict, List
from uuid import uuid4

from business_process.process_context import ProcessContext
from task_intelligence.execution_plan import ExecutionPlan


@dataclass
class ExecutionContext:
    api_path: str
    operation: str
    payload: Dict[str, Any]
    execution_plan: ExecutionPlan | None = None
    process_context: ProcessContext | None = None
    context_id: str = field(default_factory=lambda: str(uuid4()))
    selected_services: List[str] = field(default_factory=list)
    executed_services: List[str] = field(default_factory=list)
    shared_knowledge: List[Dict[str, Any]] = field(default_factory=list)
    shared_state: Dict[str, Any] = field(default_factory=dict)
    errors: List[Dict[str, Any]] = field(default_factory=list)

    def merge_shared_context(self, shared_context: Dict[str, Any]) -> None:
        knowledge = shared_context.get("shared_knowledge", [])
        for item in knowledge:
            if item not in self.shared_knowledge:
                self.shared_knowledge.append(item)

        for key, value in shared_context.items():
            if key == "shared_knowledge":
                continue
            if key not in self.shared_state:
                self.shared_state[key] = value
                continue

            current_value = self.shared_state[key]
            if isinstance(current_value, list) and isinstance(value, list):
                for item in value:
                    if item not in current_value:
                        current_value.append(item)
            elif isinstance(current_value, dict) and isinstance(value, dict):
                current_value.update(value)
            else:
                self.shared_state[key] = value

    def add_error(self, service_key: str, error: Exception) -> None:
        self.errors.append(
            {
                "service_key": service_key,
                "error_type": error.__class__.__name__,
                "message": str(error),
            }
        )
