from typing import Any, Dict, List

from pydantic import BaseModel, Field


class SuccessCriteria(BaseModel):
    required_outputs: List[str] = Field(default_factory=list)
    minimum_steps: int = 1


class FailureStrategy(BaseModel):
    strategy_type: str
    continue_on_failure: bool = False
    fallback_capabilities: List[str] = Field(default_factory=list)
    notes: str = ""


class ProcessDefinition(BaseModel):
    process_id: str
    name: str
    description: str
    required_capabilities: List[str] = Field(default_factory=list)
    execution_sequence: List[str] = Field(default_factory=list)
    dependencies: Dict[str, List[str]] = Field(default_factory=dict)
    success_criteria: SuccessCriteria
    failure_strategy: FailureStrategy


class ProcessStepSnapshot(BaseModel):
    capability_id: str
    service_plugin_key: str
    operation: str
    order: int
    status: str = "pending"
    started_at: str | None = None
    completed_at: str | None = None
    error_message: str | None = None


class ProcessRunRecord(BaseModel):
    run_id: str
    context_id: str
    process_id: str
    name: str
    description: str
    api_path: str
    operation: str
    state: str
    started_at: str
    updated_at: str
    completed_at: str | None = None
    required_capabilities: List[str] = Field(default_factory=list)
    execution_sequence: List[str] = Field(default_factory=list)
    completed_capabilities: List[str] = Field(default_factory=list)
    failed_capabilities: List[str] = Field(default_factory=list)
    executed_services: List[str] = Field(default_factory=list)
    errors: List[Dict[str, Any]] = Field(default_factory=list)
    steps: List[ProcessStepSnapshot] = Field(default_factory=list)


class ProcessStateView(BaseModel):
    process_id: str
    name: str
    description: str
    required_capabilities: List[str] = Field(default_factory=list)
    execution_sequence: List[str] = Field(default_factory=list)
    current_state: str
    last_run: ProcessRunRecord | None = None
