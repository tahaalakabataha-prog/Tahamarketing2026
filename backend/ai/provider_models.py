from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .provider_capabilities import AICapability


class ProviderRecord(BaseModel):
    provider_id: str = Field(..., min_length=2)
    name: str = Field(..., min_length=2)
    type: str = Field(..., min_length=2)
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    supported_capabilities: List[AICapability] = Field(default_factory=list)
    priority: int = 100
    enabled: bool = True
    default_provider: bool = False
    status: str = "inactive"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProviderUpsertRequest(BaseModel):
    provider_id: str = Field(..., min_length=2)
    name: str = Field(..., min_length=2)
    type: str = Field(..., min_length=2)
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    supported_capabilities: List[AICapability] = Field(default_factory=list)
    priority: int = 100
    enabled: bool = True
    default_provider: bool = False
    status: str = "inactive"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ProviderSelectionResult(BaseModel):
    selected_provider_id: Optional[str] = None
    candidate_provider_ids: List[str] = Field(default_factory=list)
    capability: AICapability
    reason: str


class ProviderPriorityUpdateRequest(BaseModel):
    priority: int = Field(..., ge=0)


class ProviderValidationResult(BaseModel):
    valid: bool
    errors: List[str] = Field(default_factory=list)
    normalized_status: str
    supported_capabilities: List[AICapability] = Field(default_factory=list)


class ProviderConnectionTestRequest(BaseModel):
    provider_id: str = Field(..., min_length=2)
    capability: AICapability
    operation_name: str = Field(default="provider_connection_test", min_length=2)


class ProviderConnectionTestResult(BaseModel):
    provider_id: str
    provider_name: str
    capability: AICapability
    success: bool
    status: str
    message: str
    routing_plan: Dict[str, Any] = Field(default_factory=dict)
