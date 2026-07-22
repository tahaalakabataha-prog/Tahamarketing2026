"""
AI Runtime — Public package surface.

Everything a consumer needs from the AI Runtime is re-exported here so
consumers never reach into private submodules.
"""
from .cache import ResponseCache, compute_cache_key
from .capabilities import AIRuntimeLLMCapability, register_default_llm_capability
from .config import (
    ProviderCredentials,
    RuntimeSettings,
    configured_provider_ids,
    get_settings,
    reload_settings,
)
from .context import (
    ContextManager,
    ConversationContext,
    MemoryContext,
    MemoryItem,
)
from .contracts import (
    ChatRequest,
    ChatResponse,
    Message,
    MessageRole,
    ProviderHealthSnapshot,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    ToolParameter,
)
from .cost_optimizer import CostEstimate, CostOptimizer
from .json_validator import extract_json, validate_against_schema
from .logs import AILogs
from .models_catalog import CATALOG, ModelSpec, compute_cost_usd, get_spec, list_models
from .monitoring import RuntimeMonitor, TokenUsageTracker
from .prompts import (
    PromptManager,
    PromptRegistry,
    PromptTemplate,
    build_default_registry,
)
from .providers import (
    AnthropicProvider,
    BaseAIProvider,
    GeminiProvider,
    OpenAIProvider,
    OpenRouterProvider,
)
from .retry import RetryPolicy, is_transient
from .router import AIRouter, RouteDecision
from .runtime import AIRuntime, BudgetExceededError, get_runtime, reset_runtime
from .tool_calling import (
    ToolNotFoundError,
    ToolRegistrationError,
    ToolRegistry,
)

__all__ = [
    "AILogs",
    "AIRouter",
    "AIRuntime",
    "AIRuntimeLLMCapability",
    "AnthropicProvider",
    "BaseAIProvider",
    "BudgetExceededError",
    "CATALOG",
    "ChatRequest",
    "ChatResponse",
    "ContextManager",
    "ConversationContext",
    "CostEstimate",
    "CostOptimizer",
    "GeminiProvider",
    "MemoryContext",
    "MemoryItem",
    "Message",
    "MessageRole",
    "ModelSpec",
    "OpenAIProvider",
    "OpenRouterProvider",
    "PromptManager",
    "PromptRegistry",
    "PromptTemplate",
    "ProviderCredentials",
    "ProviderHealthSnapshot",
    "ResponseCache",
    "RetryPolicy",
    "RouteDecision",
    "RuntimeMonitor",
    "RuntimeSettings",
    "StreamChunk",
    "TokenUsage",
    "TokenUsageTracker",
    "ToolCall",
    "ToolDefinition",
    "ToolNotFoundError",
    "ToolParameter",
    "ToolRegistrationError",
    "ToolRegistry",
    "build_default_registry",
    "compute_cache_key",
    "compute_cost_usd",
    "configured_provider_ids",
    "extract_json",
    "get_runtime",
    "get_settings",
    "get_spec",
    "is_transient",
    "list_models",
    "register_default_llm_capability",
    "reload_settings",
    "reset_runtime",
    "validate_against_schema",
]
