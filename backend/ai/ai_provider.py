from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List

from .ai_request import AIRequest
from .ai_response import AIResponse
from .provider_capabilities import AICapability


@dataclass(frozen=True)
class AIProviderMetadata:
    provider_name: str
    display_name: str
    capabilities: List[AICapability] = field(default_factory=list)
    priority: int = 100
    enabled: bool = True


class AIProvider(ABC):
    metadata: AIProviderMetadata

    @abstractmethod
    def supports(self, capability: AICapability) -> bool:
        raise NotImplementedError

    @abstractmethod
    def execute(self, request: AIRequest) -> AIResponse:
        raise NotImplementedError
