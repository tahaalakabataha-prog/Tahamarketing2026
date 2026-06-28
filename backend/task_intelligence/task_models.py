from typing import Any, Dict, List

from pydantic import BaseModel, Field


class TaskEntity(BaseModel):
    entity_type: str
    value: str
    source: str


class IntentDetectionResult(BaseModel):
    primary_intent: str
    candidate_intents: List[str] = Field(default_factory=list)
    confidence_score: float = 0.0
    reasoning: List[str] = Field(default_factory=list)


class CapabilityDefinition(BaseModel):
    capability_id: str
    service_plugin_key: str
    default_operation: str
    supported_intents: List[str] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    execution_order: int = 100
    use_rule_engine: bool = True
    use_reasoning_engine: bool = True
    use_local_ai: bool = False
    use_cloud_ai: bool = False
    description: str = ""


class TaskClassification(BaseModel):
    task_type: str
    primary_intent: str
    detected_entities: List[TaskEntity] = Field(default_factory=list)
    normalized_text: str
    capability_hints: List[str] = Field(default_factory=list)
    reasoning: List[str] = Field(default_factory=list)
    payload_snapshot: Dict[str, Any] = Field(default_factory=dict)
