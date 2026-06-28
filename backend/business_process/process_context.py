from dataclasses import dataclass, field
from typing import Any, Dict, List

from .process_models import ProcessDefinition


@dataclass
class ProcessContext:
    process_definition: ProcessDefinition
    process_state: str = "pending"
    completed_capabilities: List[str] = field(default_factory=list)
    failed_capabilities: List[str] = field(default_factory=list)
    step_outputs: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def mark_running(self) -> None:
        self.process_state = "running"

    def mark_completed(self, capability_id: str, output: Dict[str, Any]) -> None:
        if capability_id not in self.completed_capabilities:
            self.completed_capabilities.append(capability_id)
        self.step_outputs[capability_id] = output
        self.process_state = "running"

    def mark_failed(self, capability_id: str) -> None:
        if capability_id not in self.failed_capabilities:
            self.failed_capabilities.append(capability_id)
        self.process_state = "failed"

    def finalize(self) -> None:
        self.process_state = "completed" if not self.failed_capabilities else "failed"
