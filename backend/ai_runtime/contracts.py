"""
AI Runtime — Public contracts.

The AI Runtime speaks in `Message` / `ChatRequest` / `ChatResponse` — a
provider-agnostic surface. Providers translate these to their own SDK
shapes; consumers never touch a raw SDK.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Union
from uuid import uuid4

from pydantic import BaseModel, Field, ConfigDict


# ── message primitives ──────────────────────────────────────────────────────
class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Message(BaseModel):
    """A single message in a chat / completion request."""
    role: MessageRole
    content: str
    name: Optional[str] = None
    tool_call_id: Optional[str] = None  # only when role=TOOL
    tool_calls: Optional[List[Dict[str, Any]]] = None  # only when role=ASSISTANT


# ── tools ───────────────────────────────────────────────────────────────────
class ToolParameter(BaseModel):
    """JSON-Schema-compatible parameter definition."""
    type: str = "object"
    properties: Dict[str, Any] = Field(default_factory=dict)
    required: List[str] = Field(default_factory=list)


class ToolDefinition(BaseModel):
    """A tool the model may call."""
    name: str
    description: str
    parameters: ToolParameter = Field(default_factory=ToolParameter)


class ToolCall(BaseModel):
    """A single tool invocation emitted by the model."""
    id: str
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


# ── request / response ─────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    """Provider-agnostic chat / completion request."""
    model_config = ConfigDict(extra="ignore")

    request_id: str = Field(default_factory=lambda: uuid4().hex)
    messages: List[Message] = Field(default_factory=list)
    provider: Optional[str] = None  # explicit provider (else router picks)
    model: Optional[str] = None     # explicit model (else provider default)
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    stop: Optional[List[str]] = None
    stream: bool = False
    tools: List[ToolDefinition] = Field(default_factory=list)
    tool_choice: Optional[Union[str, Dict[str, Any]]] = None
    response_format: Optional[Literal["text", "json_object"]] = None
    json_schema: Optional[Dict[str, Any]] = None   # for structured output
    conversation_id: Optional[str] = None
    correlation_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    cache_key: Optional[str] = None                # explicit override
    bypass_cache: bool = False


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class ChatResponse(BaseModel):
    """Provider-agnostic response."""
    request_id: str
    provider: str
    model: str
    content: str = ""
    tool_calls: List[ToolCall] = Field(default_factory=list)
    finish_reason: Optional[str] = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    cached: bool = False
    parsed_json: Optional[Any] = None
    attempts: int = 1
    fallback_used: bool = False
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StreamChunk(BaseModel):
    """A single delta emitted during streaming."""
    request_id: str
    provider: str
    model: str
    delta: str = ""
    done: bool = False
    finish_reason: Optional[str] = None
    tool_call_delta: Optional[Dict[str, Any]] = None


# ── health ─────────────────────────────────────────────────────────────────
class ProviderHealthSnapshot(BaseModel):
    provider_id: str
    configured: bool
    status: str  # "healthy" | "degraded" | "offline" | "unknown"
    latency_ms: Optional[float] = None
    error_rate: float = 0.0
    consecutive_failures: int = 0
    last_checked_at: Optional[datetime] = None
    message: Optional[str] = None
