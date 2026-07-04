from pydantic import BaseModel, Field


class BusinessProcessSummary(BaseModel):
    process_id: str
    run_id: str
    name: str
    state: str
    completed_capabilities: list[str] = Field(default_factory=list)
    failed_capabilities: list[str] = Field(default_factory=list)
    execution_sequence: list[str] = Field(default_factory=list)