"""
Provider Runtime & Orchestration (Epic 3).

Independent, provider-agnostic layer for managing AI providers (OpenAI,
Gemini, Claude, OpenRouter, Local, …). It is a stand-alone package — it
does NOT import from `task_engine` or from any V1 module, and no concrete
SDK is referenced. Real integrations plug in later by subclassing
`BaseProvider` and registering the instance with `ProviderRegistry`.
"""
from .base import BaseProvider
from .contracts import (
    AggregateHealthReport,
    ProviderCapabilityKind,
    ProviderHealthReport,
    ProviderMetadata,
    ProviderRequest,
    ProviderResponse,
    ProviderStatus,
    RoutingStrategy,
)
from .fallback import ProviderFallbackManager
from .health import ProviderHealthManager
from .mocks import (
    MockClaudeProvider,
    MockGeminiProvider,
    MockLocalProvider,
    MockOpenAIProvider,
    MockOpenRouterProvider,
    build_default_mock_provider_registry,
)
from .rate_limiter import ProviderRateLimiter, RateLimitDecision
from .registry import ProviderRegistry
from .retry import ProviderRetryPolicy
from .router import ProviderRouter, RouterResult
from .selector import ProviderSelector

__all__ = [
    "AggregateHealthReport",
    "BaseProvider",
    "MockClaudeProvider",
    "MockGeminiProvider",
    "MockLocalProvider",
    "MockOpenAIProvider",
    "MockOpenRouterProvider",
    "ProviderCapabilityKind",
    "ProviderFallbackManager",
    "ProviderHealthManager",
    "ProviderHealthReport",
    "ProviderMetadata",
    "ProviderRateLimiter",
    "ProviderRegistry",
    "ProviderRequest",
    "ProviderResponse",
    "ProviderRetryPolicy",
    "ProviderRouter",
    "ProviderSelector",
    "ProviderStatus",
    "RateLimitDecision",
    "RoutingStrategy",
    "RouterResult",
    "build_default_mock_provider_registry",
]
