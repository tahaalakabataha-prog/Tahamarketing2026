from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .provider_capabilities import AICapability


class AIResponse(BaseModel):
    capability: AICapability
    provider_name: str
    operation_name: str
    status: str
    output_text: Optional[str] = None
    output_data: Dict[str, Any] = Field(default_factory=dict)
    reasoning_trace: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
