from typing import Any, Dict, List

from pydantic import BaseModel, Field

from .task_models import TaskEntity


class ExecutionPlanStep(BaseModel):
    step_id: str
    capability_id: str
    service_plugin_key: str
    operation: str
    order: int
    priority: str
    dependencies: List[str] = Field(default_factory=list)
    use_rule_engine: bool = True
    use_reasoning_engine: bool = True
    use_local_ai: bool = False
    use_cloud_ai: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExecutionPlan(BaseModel):
    task_type: str
    primary_intent: str
    process_id: str | None = None
    required_capabilities: List[str] = Field(default_factory=list)
    steps: List[ExecutionPlanStep] = Field(default_factory=list)
    detected_entities: List[TaskEntity] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)
    use_rule_engine: bool = True
    use_reasoning_engine: bool = True
    use_local_ai: bool = False
    use_cloud_ai: bool = False
