from pydantic import BaseModel, Field

from business_process.process_response_models import BusinessProcessSummary


class GrowthRequest(BaseModel):
    objective: str = Field(..., min_length=3)
    customer_description: str = Field(..., min_length=3)
    sector: str = Field(..., min_length=2)
    business_size: str = Field(default="")
    needs: list[str] = Field(default_factory=list)
    business_context: str = Field(default="")
    current_offer: str = Field(default="")
    constraints: list[str] = Field(default_factory=list)
    focus_area: str = Field(default="growth")


class GrowthEvidenceItem(BaseModel):
    source_file: str
    title: str
    excerpt: str
    evidence_type: str
    weight: float


class GrowthAlternative(BaseModel):
    label: str
    score: float
    reason: str


class SalesIntelligenceResponse(BaseModel):
    analysis_type: str = "sales"
    sales_summary: str
    target_segments: list[str] = Field(default_factory=list)
    value_proposition: list[str] = Field(default_factory=list)
    sales_playbook: list[str] = Field(default_factory=list)
    objection_handling: list[str] = Field(default_factory=list)
    pipeline_actions: list[str] = Field(default_factory=list)
    confidence_score: float
    evidence: list[GrowthEvidenceItem] = Field(default_factory=list)
    alternatives: list[GrowthAlternative] = Field(default_factory=list)
    core_intelligence_request_id: str
    selected_engines: list[str]
    selected_knowledge_files: list[str]
    business_process: BusinessProcessSummary | None = None


class CampaignIntelligenceResponse(BaseModel):
    analysis_type: str = "campaign"
    campaign_summary: str
    campaign_goal: str
    campaign_angles: list[str] = Field(default_factory=list)
    channel_plan: list[str] = Field(default_factory=list)
    offer_strategy: list[str] = Field(default_factory=list)
    launch_sequence: list[str] = Field(default_factory=list)
    confidence_score: float
    evidence: list[GrowthEvidenceItem] = Field(default_factory=list)
    alternatives: list[GrowthAlternative] = Field(default_factory=list)
    core_intelligence_request_id: str
    selected_engines: list[str]
    selected_knowledge_files: list[str]
    business_process: BusinessProcessSummary | None = None


class ContentIntelligenceResponse(BaseModel):
    analysis_type: str = "content"
    content_summary: str
    messaging_pillars: list[str] = Field(default_factory=list)
    hook_library: list[str] = Field(default_factory=list)
    content_plan: list[str] = Field(default_factory=list)
    call_to_action_plan: list[str] = Field(default_factory=list)
    confidence_score: float
    evidence: list[GrowthEvidenceItem] = Field(default_factory=list)
    alternatives: list[GrowthAlternative] = Field(default_factory=list)
    core_intelligence_request_id: str
    selected_engines: list[str]
    selected_knowledge_files: list[str]
    business_process: BusinessProcessSummary | None = None


class GrowthExecuteResponse(BaseModel):
    module: str = "growth"
    growth_summary: str
    north_star_goal: str
    growth_decision: str
    priority_score: float
    confidence_score: float
    sales: SalesIntelligenceResponse
    campaign: CampaignIntelligenceResponse
    content: ContentIntelligenceResponse
    unified_next_actions: list[str] = Field(default_factory=list)
    evidence: list[GrowthEvidenceItem] = Field(default_factory=list)
    alternatives: list[GrowthAlternative] = Field(default_factory=list)
    core_intelligence_request_id: str
    selected_engines: list[str]
    selected_knowledge_files: list[str]
    business_process: BusinessProcessSummary | None = None