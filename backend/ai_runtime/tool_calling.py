"""
AI Runtime — Tool calling registry & execution.

The registry stores callable Python functions annotated with a
`ToolDefinition`. Providers translate `ToolDefinition` to their SDK's
native tool schema. `execute_tool_call` runs the local callable and
returns a `tool` message ready to be appended to the conversation.
"""
from __future__ import annotations

import inspect
import json
import threading
from typing import Any, Callable, Dict, List, Optional

from .contracts import Message, MessageRole, ToolCall, ToolDefinition, ToolParameter


class ToolRegistrationError(Exception):
    pass


class ToolNotFoundError(Exception):
    pass


class ToolRegistry:
    """Thread-safe, in-process registry of callable tools."""

    def __init__(self) -> None:
        self._tools: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    # ── registration ──
    def register(
        self,
        name: str,
        callable_: Callable[..., Any],
        description: str,
        parameters: Optional[ToolParameter] = None,
    ) -> ToolDefinition:
        if not name or not callable(callable_):
            raise ToolRegistrationError("tool requires a name and a callable")
        definition = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters or ToolParameter(),
        )
        with self._lock:
            self._tools[name] = {"definition": definition, "callable": callable_}
        return definition

    def unregister(self, name: str) -> None:
        with self._lock:
            self._tools.pop(name, None)

    def clear(self) -> None:
        with self._lock:
            self._tools.clear()

    # ── query ──
    def has(self, name: str) -> bool:
        with self._lock:
            return name in self._tools

    def list_definitions(self, names: Optional[List[str]] = None) -> List[ToolDefinition]:
        with self._lock:
            if names is None:
                return [entry["definition"] for entry in self._tools.values()]
            return [
                self._tools[name]["definition"]
                for name in names
                if name in self._tools
            ]

    # ── execution ──
    def execute(self, tool_call: ToolCall) -> Message:
        with self._lock:
            entry = self._tools.get(tool_call.name)
        if entry is None:
            raise ToolNotFoundError(f"tool '{tool_call.name}' is not registered")
        callable_ = entry["callable"]
        try:
            signature = inspect.signature(callable_)
            bound = signature.bind_partial(**(tool_call.arguments or {}))
            result = callable_(*bound.args, **bound.kwargs)
        except Exception as error:  # noqa: BLE001 — surface tool errors to model
            payload = {"error": str(error)}
        else:
            payload = {"result": result}
        return Message(
            role=MessageRole.TOOL,
            content=json.dumps(payload, ensure_ascii=False, default=str),
            tool_call_id=tool_call.id,
            name=tool_call.name,
        )
