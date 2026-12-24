from pydantic import BaseModel, Field


class UnifiedWorkspaceRequest(BaseModel):
    request_text: str = Field(..., min_length=3)
    sector: str = Field(default="")
    customer_description: str = Field(default="")
    business_size: str = Field(default="")
    needs: list[str] = Field(default_factory=list)
    business_context: str = Field(default="")
    current_offer: str = Field(default="")
    constraints: list[str] = Field(default_factory=list)


class UnifiedWorkspaceResponse(BaseModel):
    marketing_draft: dict = Field(default_factory=dict)
    request_text: str
    normalized_request: dict
    pipeline: dict
    analysis: dict
    recommendations: dict
    growth_plan: dict
    next_steps: list[str] = Field(default_factory=list)
    executed_processes: list[dict] = Field(default_factory=list)
    service_results: dict = Field(default_factory=dict)
    business_process: dict | None = None
    errors: list[dict] = Field(default_factory=list)