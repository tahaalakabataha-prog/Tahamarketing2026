"""
Brain Framework — Brain Tool Manager + Brain Prompt Manager.

Both delegate to AI Runtime when available. They are framework-scoped
(shared across brains) but expose per-brain views so a brain can
register private tools/prompts that only it can call.
"""
from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional

# AI Runtime is optional — import lazily below.


# ─── ToolManager ─────────────────────────────────────────────────────────
class BrainToolManager:
    """
    Wraps AI Runtime's global ToolRegistry when available and adds
    per-brain scoping. A brain can:
      · register a private tool (only itself can invoke)
      · register a shared tool (visible to all brains)
      · list all tools it can see (private + shared)
    """

    def __init__(self) -> None:
        self._shared_names: set[str] = set()
        self._private: Dict[str, Dict[str, Callable[..., Any]]] = {}
        self._private_definitions: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._lock = threading.Lock()
        self._runtime_tools = None
        try:
            from ai_runtime import get_runtime
            self._runtime_tools = get_runtime().tools
        except Exception:  # noqa: BLE001
            self._runtime_tools = None

    def register_shared(
        self, name: str, callable_: Callable[..., Any],
        description: str, parameters: Optional[Dict[str, Any]] = None,
    ) -> None:
        if self._runtime_tools is not None:
            from ai_runtime import ToolParameter
            self._runtime_tools.register(
                name=name, callable_=callable_, description=description,
                parameters=ToolParameter(**(parameters or {})),
            )
        with self._lock:
            self._shared_names.add(name)

    def register_private(
        self, brain_id: str, name: str, callable_: Callable[..., Any],
        description: str, parameters: Optional[Dict[str, Any]] = None,
    ) -> None:
        with self._lock:
            self._private.setdefault(brain_id, {})[name] = callable_
            self._private_definitions.setdefault(brain_id, {})[name] = {
                "name": name, "description": description,
                "parameters": parameters or {"type": "object", "properties": {}, "required": []},
            }

    def list_tools_for(self, brain_id: str) -> Dict[str, List[Dict[str, Any]]]:
        with self._lock:
            private = list(self._private_definitions.get(brain_id, {}).values())
            shared = list(self._shared_names)
        return {"private": private, "shared": shared}

    def execute(self, brain_id: str, name: str, arguments: Dict[str, Any]) -> Any:
        with self._lock:
            private_callables = self._private.get(brain_id, {})
        if name in private_callables:
            return private_callables[name](**arguments)
        if self._runtime_tools is not None and self._runtime_tools.has(name):
            from ai_runtime import ToolCall
            from uuid import uuid4
            call = ToolCall(id=uuid4().hex, name=name, arguments=arguments)
            message = self._runtime_tools.execute(call)
            return message.content
        raise LookupError(f"tool '{name}' not accessible for brain '{brain_id}'")

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "shared_tools": sorted(self._shared_names),
                "private_by_brain": {
                    bid: sorted(defs.keys()) for bid, defs in self._private_definitions.items()
                },
                "runtime_tools_bound": self._runtime_tools is not None,
            }


# ─── PromptManager ───────────────────────────────────────────────────────
class BrainPromptManager:
    """Framework-scoped prompt registry with per-brain templates.

    Shared prompts land in the AI Runtime's registry (if present) so any
    consumer can use them. Private ones live locally and are surfaced
    only to the owning brain.
    """

    def __init__(self) -> None:
        self._private_templates: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._shared_names: set[str] = set()
        self._lock = threading.Lock()
        self._runtime_registry = None
        try:
            from ai_runtime import get_runtime
            self._runtime_registry = get_runtime().prompt_registry
        except Exception:  # noqa: BLE001
            self._runtime_registry = None

    def register_shared(
        self, *, name: str, system: str, user: str,
        variables: Optional[List[str]] = None, output_format: str = "text",
        tags: Optional[List[str]] = None, description: str = "",
    ) -> None:
        if self._runtime_registry is not None:
            from ai_runtime import PromptTemplate
            self._runtime_registry.register(PromptTemplate(
                name=name, system=system, user=user,
                variables=list(variables or []), output_format=output_format,
                tags=list(tags or []), description=description,
            ), overwrite=True)
        with self._lock:
            self._shared_names.add(name)

    def register_private(
        self, brain_id: str, *, name: str, system: str, user: str,
        variables: Optional[List[str]] = None, output_format: str = "text",
        tags: Optional[List[str]] = None, description: str = "",
    ) -> None:
        with self._lock:
            self._private_templates.setdefault(brain_id, {})[name] = {
                "name": name, "system": system, "user": user,
                "variables": list(variables or []),
                "output_format": output_format,
                "tags": list(tags or []),
                "description": description,
            }

    def render(self, brain_id: str, name: str, values: Dict[str, Any]) -> Dict[str, str]:
        # Look up private first, then shared (via AI Runtime).
        with self._lock:
            private = self._private_templates.get(brain_id, {}).get(name)
        if private:
            return {"system": _substitute(private["system"], values),
                    "user": _substitute(private["user"], values)}
        if self._runtime_registry is not None:
            try:
                template = self._runtime_registry.get(name)
                from ai_runtime import PromptManager
                messages = PromptManager().render(template, values)
                system = next((m.content for m in messages if m.role.value == "system"), "")
                user = next((m.content for m in messages if m.role.value == "user"), "")
                return {"system": system, "user": user}
            except Exception:  # noqa: BLE001
                pass
        raise LookupError(f"prompt '{name}' not found for brain '{brain_id}'")

    def list_prompts_for(self, brain_id: str) -> Dict[str, List[str]]:
        with self._lock:
            private = list(self._private_templates.get(brain_id, {}).keys())
            shared = list(self._shared_names)
        return {"private": private, "shared": shared}


# ─── helpers ─────────────────────────────────────────────────────────────
import re
_VARIABLE_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def _substitute(text: str, values: Dict[str, Any]) -> str:
    def _replace(m: "re.Match[str]") -> str:
        key = m.group(1)
        if key not in values:
            return "{" + key + "}"
        v = values[key]
        if isinstance(v, (list, tuple)):
            return ", ".join(str(x) for x in v)
        return str(v)
    return _VARIABLE_RE.sub(_replace, text or "")
