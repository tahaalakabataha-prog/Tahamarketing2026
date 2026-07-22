"""
Real AI-Runtime-backed capability implementations for the V2 Capability
Runtime (Epic 2).

These subclasses of `LLMCapability` route their `_run()` calls through
`AIRuntime.chat()` instead of returning canned data. Adding these does
not break the existing mocks — mocks continue to work for tests.
"""
from __future__ import annotations

from typing import Any, Dict

from task_engine.capabilities.contracts import CapabilityKind, CapabilityMetadata
from task_engine.capabilities.interfaces import LLMCapability

from .contracts import ChatRequest, Message, MessageRole
from .runtime import AIRuntime, get_runtime


class AIRuntimeLLMCapability(LLMCapability):
    """
    An LLM capability that delegates to the AI Runtime.

    `provider` and `model` are optional — omitted → runtime router picks.
    """

    def __init__(
        self,
        *,
        capability_id: str = "llm.ai_runtime",
        provider: str | None = None,
        model: str | None = None,
        default_system: str | None = None,
        runtime: AIRuntime | None = None,
    ) -> None:
        metadata = CapabilityMetadata(
            id=capability_id,
            kind=CapabilityKind.LLM,
            provider=provider or "ai_runtime",
            model=model or "runtime-default",
            description="LLM capability backed by AIRuntime (multi-provider).",
            supports_streaming=True,
            supports_tools=True,
            cost_estimation=0.0,
        )
        super().__init__(metadata)
        self._provider = provider
        self._model = model
        self._default_system = default_system
        self._runtime = runtime or get_runtime()

    def generate(self, prompt: str, **options: Any) -> Dict[str, Any]:
        messages = []
        system = options.pop("system", None) or self._default_system
        if system:
            messages.append(Message(role=MessageRole.SYSTEM, content=str(system)))
        messages.append(Message(role=MessageRole.USER, content=prompt))
        request = ChatRequest(
            messages=messages,
            provider=self._provider,
            model=self._model,
            temperature=options.pop("temperature", None),
            max_tokens=options.pop("max_tokens", None),
            top_p=options.pop("top_p", None),
            stop=options.pop("stop", None),
            response_format=options.pop("response_format", None),
            json_schema=options.pop("json_schema", None),
            conversation_id=options.pop("conversation_id", None),
            correlation_id=options.pop("correlation_id", None),
            metadata=options.pop("metadata", {}) or {},
        )
        response = self._runtime.chat(request)
        return {
            "text": response.content,
            "provider": response.provider,
            "model": response.model,
            "finish_reason": response.finish_reason,
            "cached": response.cached,
            "parsed_json": response.parsed_json,
            "tool_calls": [tc.model_dump() for tc in response.tool_calls],
            "attempts": response.attempts,
            "fallback_used": response.fallback_used,
            "error": response.error,
            # Control keys — stripped by BaseCapability before returning to caller.
            "_input_tokens": response.usage.input_tokens,
            "_output_tokens": response.usage.output_tokens,
            "_cost": response.cost_usd,
            "_confidence": 0.0 if response.error else 1.0,
        }


def register_default_llm_capability(
    registry=None,
    runtime: AIRuntime | None = None,
) -> AIRuntimeLLMCapability:
    """
    Register a single default LLM capability with a given Capability
    Registry, backed by the AI runtime. Idempotent. If no registry given,
    creates a new one (useful for scoped testing).
    """
    from task_engine.capabilities.registry import CapabilityRegistry  # local import

    active_registry = registry or CapabilityRegistry()
    capability = AIRuntimeLLMCapability(runtime=runtime)
    try:
        active_registry.register(capability)
    except Exception:  # noqa: BLE001 — already registered
        pass
    return capability
