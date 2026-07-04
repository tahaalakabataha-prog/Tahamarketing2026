from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4

from .process_models import ProcessDefinition, ProcessRunRecord, ProcessStepSnapshot


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ProcessContext:
    process_definition: ProcessDefinition
    api_path: str
    operation: str
    context_id: str
    run_id: str = field(default_factory=lambda: str(uuid4()))
    process_state: str = "pending"
    started_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    completed_at: str | None = None
    completed_capabilities: List[str] = field(default_factory=list)
    failed_capabilities: List[str] = field(default_factory=list)
    step_outputs: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    step_snapshots: Dict[str, ProcessStepSnapshot] = field(default_factory=dict)

    def touch(self) -> None:
        self.updated_at = _utc_now()

    def mark_running(self) -> None:
        self.process_state = "running"
        self.touch()

    def mark_step_running(self, capability_id: str) -> None:
        step = self.step_snapshots.get(capability_id)
        if not step:
            return
        if not step.started_at:
            step.started_at = _utc_now()
        step.status = "running"
        self.process_state = "running"
        self.touch()

    def mark_completed(self, capability_id: str, output: Dict[str, Any]) -> None:
        if capability_id not in self.completed_capabilities:
            self.completed_capabilities.append(capability_id)
        self.step_outputs[capability_id] = output
        step = self.step_snapshots.get(capability_id)
        if step:
            if not step.started_at:
                step.started_at = _utc_now()
            step.status = "completed"
            step.completed_at = _utc_now()
            step.error_message = None
        self.process_state = "running"
        self.touch()

    def mark_failed(self, capability_id: str, error_message: str | None = None) -> None:
        if capability_id not in self.failed_capabilities:
            self.failed_capabilities.append(capability_id)
        step = self.step_snapshots.get(capability_id)
        if step:
            if not step.started_at:
                step.started_at = _utc_now()
            step.status = "failed"
            step.completed_at = _utc_now()
            step.error_message = error_message
        self.process_state = "failed"
        self.touch()

    def finalize(self) -> None:
        self.process_state = "completed" if not self.failed_capabilities else "failed"
        self.completed_at = _utc_now()
        self.touch()

    def to_record(self, executed_services: List[str], errors: List[Dict[str, Any]]) -> ProcessRunRecord:
        ordered_steps = sorted(self.step_snapshots.values(), key=lambda item: item.order)
        return ProcessRunRecord(
            run_id=self.run_id,
            context_id=self.context_id,
            process_id=self.process_definition.process_id,
            name=self.process_definition.name,
            description=self.process_definition.description,
            api_path=self.api_path,
            operation=self.operation,
            state=self.process_state,
            started_at=self.started_at,
            updated_at=self.updated_at,
            completed_at=self.completed_at,
            required_capabilities=self.process_definition.required_capabilities,
            execution_sequence=self.process_definition.execution_sequence,
            completed_capabilities=self.completed_capabilities,
            failed_capabilities=self.failed_capabilities,
            executed_services=executed_services,
            errors=errors,
            steps=ordered_steps,
        )
