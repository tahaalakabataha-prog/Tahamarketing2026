"""
AI Runtime — Real providers (production).

Every provider here subclasses `BaseAIProvider` — a thin extension of
`ChatRequest → ChatResponse`. Providers are lazy: no SDK is imported until
the first call, and any provider without an API key marks itself OFFLINE
without raising. This lets the runtime boot on a fresh machine with zero
keys and expose a functional diagnostics surface.

Providers implemented:
  · OpenAIProvider        — official openai SDK
  · AnthropicProvider     — official anthropic SDK
  · GeminiProvider        — official google-generativeai SDK
  · OpenRouterProvider    — OpenAI-compatible endpoint via openai SDK
"""
from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, Iterable, Iterator, List, Optional
from uuid import uuid4

from .config import ProviderCredentials, get_settings
from .contracts import (
    ChatRequest,
    ChatResponse,
    Message,
    MessageRole,
    ProviderHealthSnapshot,
    StreamChunk,
    ToolCall,
    ToolDefinition,
    TokenUsage,
)
from .models_catalog import compute_cost_usd


# ── base ────────────────────────────────────────────────────────────────────
class BaseAIProvider(ABC):
    provider_id: str = "abstract"

    def __init__(self, credentials: ProviderCredentials) -> None:
        self._credentials = credentials
        self._consecutive_failures = 0
        self._total_calls = 0
        self._total_failures = 0
        self._last_error: Optional[str] = None
        self._last_checked_at: Optional[float] = None

    # ── identity ──
    @property
    def credentials(self) -> ProviderCredentials:
        return self._credentials

    @property
    def is_configured(self) -> bool:
        return self._credentials.is_configured or bool(get_settings().emergent_llm_key)

    def default_model(self) -> str:
        return self._credentials.default_model or get_settings().default_models.get(self.provider_id, "")

    # ── stats ──
    def _register_success(self) -> None:
        self._total_calls += 1
        self._consecutive_failures = 0
        self._last_error = None

    def _register_failure(self, error: str) -> None:
        self._total_calls += 1
        self._total_failures += 1
        self._consecutive_failures += 1
        self._last_error = error

    def snapshot(self) -> ProviderHealthSnapshot:
        error_rate = (self._total_failures / self._total_calls) if self._total_calls else 0.0
        if not self.is_configured:
            status = "offline"
            message = "API key not configured."
        elif self._consecutive_failures >= 3:
            status = "degraded"
            message = self._last_error or "consecutive failures"
        else:
            status = "healthy"
            message = "ok"
        return ProviderHealthSnapshot(
            provider_id=self.provider_id,
            configured=self.is_configured,
            status=status,
            error_rate=round(error_rate, 4),
            consecutive_failures=self._consecutive_failures,
            last_checked_at=None,
            message=message,
        )

    # ── public API ──
    def chat(self, request: ChatRequest) -> ChatResponse:
        if not self.is_configured:
            self._register_failure("provider not configured")
            return ChatResponse(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self.default_model(),
                error=f"{self.provider_id}: API key not configured.",
            )
        start = time.perf_counter()
        try:
            response = self._chat(request)
            self._register_success()
            response.latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if not response.cost_usd:
                response.cost_usd = compute_cost_usd(
                    self.provider_id, response.model,
                    response.usage.input_tokens, response.usage.output_tokens,
                )
            return response
        except Exception as error:  # noqa: BLE001 — surface as ChatResponse.error
            self._register_failure(str(error))
            return ChatResponse(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self.default_model(),
                error=str(error),
                latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            )

    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        if not self.is_configured:
            self._register_failure("provider not configured")
            yield StreamChunk(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self.default_model(),
                delta="", done=True, finish_reason="error",
            )
            return
        try:
            yield from self._stream(request)
            self._register_success()
        except Exception as error:  # noqa: BLE001
            self._register_failure(str(error))
            yield StreamChunk(
                request_id=request.request_id, provider=self.provider_id,
                model=request.model or self.default_model(),
                delta=f"[stream error] {error}", done=True, finish_reason="error",
            )

    # ── extension points ──
    @abstractmethod
    def _chat(self, request: ChatRequest) -> ChatResponse: ...

    def _stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        """
        Default streaming: fall back to a non-streaming call and emit a
        single chunk. Real providers override this with their SDK's
        streaming API.
        """
        response = self._chat(request)
        yield StreamChunk(
            request_id=response.request_id, provider=response.provider,
            model=response.model, delta=response.content, done=True,
            finish_reason=response.finish_reason,
        )


# ── OpenAI (and OpenRouter, which is OpenAI-compatible) ────────────────────
def _openai_style_tools(tools: Iterable[ToolDefinition]) -> List[Dict[str, Any]]:
    return [{
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters.model_dump(),
        },
    } for tool in tools]


def _openai_messages(messages: Iterable[Message]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for msg in messages:
        entry: Dict[str, Any] = {"role": msg.role.value, "content": msg.content}
        if msg.name:
            entry["name"] = msg.name
        if msg.tool_call_id:
            entry["tool_call_id"] = msg.tool_call_id
        if msg.tool_calls:
            entry["tool_calls"] = msg.tool_calls
        out.append(entry)
    return out


class _OpenAICompatibleProvider(BaseAIProvider):
    """Shared logic between OpenAI and OpenRouter (identical wire format)."""

    def _client(self):
        from openai import OpenAI  # local import — SDK optional at boot
        api_key = self._credentials.api_key or get_settings().emergent_llm_key
        return OpenAI(
            api_key=api_key,
            base_url=self._credentials.base_url,
            organization=self._credentials.organization,
            timeout=get_settings().request_timeout_seconds,
        )

    def _chat(self, request: ChatRequest) -> ChatResponse:
        client = self._client()
        model = request.model or self.default_model()
        payload: Dict[str, Any] = {
            "model": model,
            "messages": _openai_messages(request.messages),
        }
        settings = get_settings()
        payload["temperature"] = request.temperature if request.temperature is not None else settings.default_temperature
        payload["max_tokens"] = request.max_tokens or settings.max_output_tokens
        if request.top_p is not None:
            payload["top_p"] = request.top_p
        if request.stop:
            payload["stop"] = request.stop
        if request.tools:
            payload["tools"] = _openai_style_tools(request.tools)
            if request.tool_choice is not None:
                payload["tool_choice"] = request.tool_choice
        if request.response_format == "json_object":
            payload["response_format"] = {"type": "json_object"}

        completion = client.chat.completions.create(**payload)
        choice = completion.choices[0]
        content = choice.message.content or ""
        tool_calls: List[ToolCall] = []
        raw_tool_calls = getattr(choice.message, "tool_calls", None) or []
        for entry in raw_tool_calls:
            fn = getattr(entry, "function", None)
            args_raw = getattr(fn, "arguments", "{}") if fn is not None else "{}"
            try:
                args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw or {})
            except json.JSONDecodeError:
                args = {"__raw__": args_raw}
            tool_calls.append(ToolCall(
                id=getattr(entry, "id", None) or uuid4().hex,
                name=getattr(fn, "name", "") if fn is not None else "",
                arguments=args,
            ))
        usage = getattr(completion, "usage", None)
        return ChatResponse(
            request_id=request.request_id,
            provider=self.provider_id, model=model, content=content,
            tool_calls=tool_calls,
            finish_reason=getattr(choice, "finish_reason", None),
            usage=TokenUsage(
                input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                total_tokens=getattr(usage, "total_tokens", 0) or 0,
            ),
        )

    def _stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        client = self._client()
        model = request.model or self.default_model()
        settings = get_settings()
        payload: Dict[str, Any] = {
            "model": model,
            "messages": _openai_messages(request.messages),
            "temperature": request.temperature if request.temperature is not None else settings.default_temperature,
            "max_tokens": request.max_tokens or settings.max_output_tokens,
            "stream": True,
        }
        if request.tools:
            payload["tools"] = _openai_style_tools(request.tools)
        stream = client.chat.completions.create(**payload)
        finish_reason: Optional[str] = None
        for chunk in stream:
            choice = chunk.choices[0]
            delta = getattr(choice.delta, "content", None) or ""
            finish_reason = getattr(choice, "finish_reason", None) or finish_reason
            if delta:
                yield StreamChunk(
                    request_id=request.request_id, provider=self.provider_id,
                    model=model, delta=delta, done=False,
                )
        yield StreamChunk(
            request_id=request.request_id, provider=self.provider_id, model=model,
            delta="", done=True, finish_reason=finish_reason,
        )


class OpenAIProvider(_OpenAICompatibleProvider):
    provider_id = "openai"


class OpenRouterProvider(_OpenAICompatibleProvider):
    provider_id = "openrouter"


# ── Anthropic (Claude) ──────────────────────────────────────────────────────
def _anthropic_tools(tools: Iterable[ToolDefinition]) -> List[Dict[str, Any]]:
    return [{
        "name": tool.name,
        "description": tool.description,
        "input_schema": tool.parameters.model_dump(),
    } for tool in tools]


def _split_system(messages: Iterable[Message]) -> tuple[str, List[Dict[str, Any]]]:
    systems: List[str] = []
    conversation: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.role == MessageRole.SYSTEM:
            if msg.content:
                systems.append(msg.content)
            continue
        # Anthropic uses "user"/"assistant" only. Map TOOL → user with tool_result.
        if msg.role == MessageRole.TOOL:
            conversation.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": msg.tool_call_id or "",
                    "content": msg.content,
                }],
            })
            continue
        role = "assistant" if msg.role == MessageRole.ASSISTANT else "user"
        conversation.append({"role": role, "content": msg.content})
    return "\n\n".join(systems), conversation


class AnthropicProvider(BaseAIProvider):
    provider_id = "anthropic"

    def _client(self):
        import anthropic  # local import
        api_key = self._credentials.api_key or get_settings().emergent_llm_key
        return anthropic.Anthropic(
            api_key=api_key,
            base_url=self._credentials.base_url,
            timeout=get_settings().request_timeout_seconds,
        )

    def _chat(self, request: ChatRequest) -> ChatResponse:
        client = self._client()
        model = request.model or self.default_model()
        system_text, conversation = _split_system(request.messages)
        settings = get_settings()
        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": request.max_tokens or settings.max_output_tokens,
            "temperature": request.temperature if request.temperature is not None else settings.default_temperature,
            "messages": conversation,
        }
        if system_text:
            payload["system"] = system_text
        if request.tools:
            payload["tools"] = _anthropic_tools(request.tools)

        message = client.messages.create(**payload)
        text_chunks: List[str] = []
        tool_calls: List[ToolCall] = []
        for block in getattr(message, "content", []) or []:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                text_chunks.append(getattr(block, "text", "") or "")
            elif block_type == "tool_use":
                tool_calls.append(ToolCall(
                    id=getattr(block, "id", None) or uuid4().hex,
                    name=getattr(block, "name", ""),
                    arguments=dict(getattr(block, "input", {}) or {}),
                ))
        usage = getattr(message, "usage", None)
        return ChatResponse(
            request_id=request.request_id, provider=self.provider_id, model=model,
            content="".join(text_chunks), tool_calls=tool_calls,
            finish_reason=getattr(message, "stop_reason", None),
            usage=TokenUsage(
                input_tokens=getattr(usage, "input_tokens", 0) or 0,
                output_tokens=getattr(usage, "output_tokens", 0) or 0,
                total_tokens=(getattr(usage, "input_tokens", 0) or 0)
                + (getattr(usage, "output_tokens", 0) or 0),
            ),
        )

    def _stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        client = self._client()
        model = request.model or self.default_model()
        system_text, conversation = _split_system(request.messages)
        settings = get_settings()
        with client.messages.stream(
            model=model,
            max_tokens=request.max_tokens or settings.max_output_tokens,
            temperature=request.temperature if request.temperature is not None else settings.default_temperature,
            system=system_text or None,
            messages=conversation,
        ) as stream:
            for text_delta in stream.text_stream:
                yield StreamChunk(
                    request_id=request.request_id, provider=self.provider_id,
                    model=model, delta=text_delta or "", done=False,
                )
            final = stream.get_final_message()
        yield StreamChunk(
            request_id=request.request_id, provider=self.provider_id, model=model,
            delta="", done=True, finish_reason=getattr(final, "stop_reason", None),
        )


# ── Gemini ─────────────────────────────────────────────────────────────────
def _gemini_history(messages: Iterable[Message]) -> tuple[str, List[Dict[str, Any]]]:
    systems: List[str] = []
    contents: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.role == MessageRole.SYSTEM:
            if msg.content:
                systems.append(msg.content)
            continue
        role = "model" if msg.role == MessageRole.ASSISTANT else "user"
        contents.append({"role": role, "parts": [{"text": msg.content}]})
    return "\n\n".join(systems), contents


def _gemini_tools(tools: Iterable[ToolDefinition]) -> List[Dict[str, Any]]:
    return [{
        "function_declarations": [{
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters.model_dump(),
        } for tool in tools],
    }]


class GeminiProvider(BaseAIProvider):
    provider_id = "gemini"

    def _configure(self):
        import google.generativeai as genai  # local import
        api_key = self._credentials.api_key or get_settings().emergent_llm_key
        if not api_key:
            raise RuntimeError("gemini: API key not configured")
        genai.configure(api_key=api_key)
        return genai

    def _chat(self, request: ChatRequest) -> ChatResponse:
        genai = self._configure()
        model_name = request.model or self.default_model()
        system_text, contents = _gemini_history(request.messages)
        settings = get_settings()
        generation_config: Dict[str, Any] = {
            "temperature": request.temperature if request.temperature is not None else settings.default_temperature,
            "max_output_tokens": request.max_tokens or settings.max_output_tokens,
        }
        if request.top_p is not None:
            generation_config["top_p"] = request.top_p
        if request.response_format == "json_object":
            generation_config["response_mime_type"] = "application/json"
        model_kwargs: Dict[str, Any] = {"generation_config": generation_config}
        if system_text:
            model_kwargs["system_instruction"] = system_text
        if request.tools:
            model_kwargs["tools"] = _gemini_tools(request.tools)
        model = genai.GenerativeModel(model_name=model_name, **model_kwargs)
        response = model.generate_content(contents)

        text = ""
        tool_calls: List[ToolCall] = []
        try:
            text = response.text or ""
        except Exception:  # noqa: BLE001 — tool-only response has no .text
            text = ""
        candidates = getattr(response, "candidates", None) or []
        for candidate in candidates:
            content = getattr(candidate, "content", None)
            parts = getattr(content, "parts", None) or []
            for part in parts:
                fn_call = getattr(part, "function_call", None)
                if fn_call is not None and getattr(fn_call, "name", None):
                    args = getattr(fn_call, "args", None) or {}
                    tool_calls.append(ToolCall(
                        id=uuid4().hex,
                        name=fn_call.name,
                        arguments=dict(args),
                    ))
        usage = getattr(response, "usage_metadata", None)
        return ChatResponse(
            request_id=request.request_id, provider=self.provider_id, model=model_name,
            content=text, tool_calls=tool_calls,
            finish_reason=getattr(candidates[0], "finish_reason", None) if candidates else None,
            usage=TokenUsage(
                input_tokens=getattr(usage, "prompt_token_count", 0) or 0,
                output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
                total_tokens=getattr(usage, "total_token_count", 0) or 0,
            ),
        )

    def _stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        genai = self._configure()
        model_name = request.model or self.default_model()
        system_text, contents = _gemini_history(request.messages)
        settings = get_settings()
        model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction=system_text or None,
            generation_config={
                "temperature": request.temperature if request.temperature is not None else settings.default_temperature,
                "max_output_tokens": request.max_tokens or settings.max_output_tokens,
            },
        )
        stream = model.generate_content(contents, stream=True)
        finish_reason: Optional[str] = None
        for chunk in stream:
            try:
                delta = chunk.text or ""
            except Exception:  # noqa: BLE001
                delta = ""
            candidates = getattr(chunk, "candidates", None) or []
            if candidates:
                finish_reason = getattr(candidates[0], "finish_reason", None) or finish_reason
            if delta:
                yield StreamChunk(
                    request_id=request.request_id, provider=self.provider_id,
                    model=model_name, delta=delta, done=False,
                )
        yield StreamChunk(
            request_id=request.request_id, provider=self.provider_id,
            model=model_name, delta="", done=True, finish_reason=finish_reason,
        )
