from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .provider_capabilities import AICapability


class AIRequest(BaseModel):
    capability: AICapability
    operation_name: str = Field(..., min_length=2)
    input_text: Optional[str] = None
    messages: List[Dict[str, Any]] = Field(default_factory=list)
    context: Dict[str, Any] = Field(default_factory=dict)
    preferred_provider: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
