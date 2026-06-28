from typing import Dict, List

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
