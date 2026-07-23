"""
Brain Framework — Context, Shared Memory, Knowledge Layer.

Three related pieces that give brains a uniform view of "what they know":

  · `BrainContextManager` — assembles a per-request context dict for a
    brain (mirrors AI Runtime's assembler but scoped per-brain).
  · `BrainSharedMemory` — a K/V store that all brains can read/write.
    Persistent when `ai_runtime.MemoryContext` is available, else in-mem.
  · `BrainKnowledgeLayer` — read-only wrapper over the platform's core
    knowledge service (delegates to `CoreIntelligenceEngine`).
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


# ─── BrainContextManager ─────────────────────────────────────────────────
class BrainContextManager:
    """Per-brain scoped context assembler."""

    def __init__(self, *, shared_memory: Optional["BrainSharedMemory"] = None) -> None:
        self._shared_memory = shared_memory
        self._per_brain_context: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def set_static_context(self, brain_id: str, context: Dict[str, Any]) -> None:
        with self._lock:
            self._per_brain_context[brain_id] = dict(context)

    def get_static_context(self, brain_id: str) -> Dict[str, Any]:
        with self._lock:
            return dict(self._per_brain_context.get(brain_id, {}))

    def clear_static_context(self, brain_id: str) -> None:
        with self._lock:
            self._per_brain_context.pop(brain_id, None)

    def assemble(
        self,
        brain_id: str,
        *,
        request_context: Optional[Dict[str, Any]] = None,
        prior_outputs: Optional[List[Dict[str, Any]]] = None,
        memory_keys: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        context: Dict[str, Any] = {
            "brain_id": brain_id,
            "assembled_at": datetime.now(timezone.utc).isoformat(),
            "request_context": dict(request_context or {}),
            "prior_outputs": list(prior_outputs or []),
            "static_context": self.get_static_context(brain_id),
        }
        if self._shared_memory is not None and memory_keys:
            shared_view: Dict[str, Any] = {}
            for key in memory_keys:
                value = self._shared_memory.get(key)
                if value is not None:
                    shared_view[key] = value
            context["shared_memory"] = shared_view
        return context


# ─── BrainSharedMemory ────────────────────────────────────────────────────
class BrainSharedMemory:
    """K/V store shared across all brains. Persistent if AI Runtime is available."""

    _SCOPE = "brain_framework:shared"

    def __init__(self) -> None:
        self._local: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._backing = None
        try:
            from ai_runtime import MemoryContext  # optional
            self._backing = MemoryContext()
        except Exception:  # noqa: BLE001
            self._backing = None

    @property
    def persistent(self) -> bool:
        return self._backing is not None and getattr(self._backing, "persistent", False)

    def put(self, key: str, value: Any, *, tags: Optional[List[str]] = None) -> None:
        if self._backing is not None:
            try:
                self._backing.put(self._SCOPE, key, value, tags=list(tags or []))
                return
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._local[key] = {"value": value, "tags": list(tags or []),
                                "updated_at": datetime.now(timezone.utc).isoformat()}

    def get(self, key: str) -> Optional[Any]:
        if self._backing is not None:
            try:
                item = self._backing.get(self._SCOPE, key)
                if item is not None:
                    return item.value
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            entry = self._local.get(key)
        return entry["value"] if entry else None

    def search(self, *, tag: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        if self._backing is not None:
            try:
                items = self._backing.search(self._SCOPE, tag=tag, limit=limit)
                return [{"key": i.key, "value": i.value, "tags": i.tags} for i in items]
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            entries = self._local
        rows = [{"key": k, "value": v["value"], "tags": v["tags"]} for k, v in entries.items()]
        if tag:
            rows = [r for r in rows if tag in r["tags"]]
        return rows[: max(1, limit)]

    def delete(self, key: str) -> None:
        if self._backing is not None:
            try:
                self._backing.delete(self._SCOPE, key)
                return
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._local.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._local.clear()


# ─── BrainKnowledgeLayer ─────────────────────────────────────────────────
class BrainKnowledgeLayer:
    """Uniform read-only wrapper over the platform knowledge base.

    Delegates to the existing `CoreIntelligenceEngine` if a project root
    is provided; otherwise operates as an empty stub (still safe to use).
    """

    def __init__(self, *, project_root: Optional[str] = None) -> None:
        self._project_root = project_root
        self._engine = None
        if project_root:
            try:
                from pathlib import Path
                from core_intelligence.engine import CoreIntelligenceEngine
                self._engine = CoreIntelligenceEngine(Path(project_root))
            except Exception:  # noqa: BLE001
                self._engine = None

    def search(self, query: str, *, engines: Optional[List[str]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"query": query, "matches": [], "engines_used": []}
        try:
            from core_intelligence.models import IntelligenceRequest
            response = self._engine.handle(IntelligenceRequest(
                objective=query, requested_engines=engines or [],
            ))
            return {
                "query": query,
                "matches": [b.model_dump() for b in getattr(response, "bundles", [])],
                "engines_used": [b.engine_id for b in getattr(response, "bundles", [])],
            }
        except Exception as error:  # noqa: BLE001
            return {"query": query, "matches": [], "error": str(error)}

    def catalog(self) -> Dict[str, Any]:
        if self._engine is None:
            return {"engines": [], "note": "knowledge engine not initialized"}
        try:
            return self._engine.catalog()
        except Exception as error:  # noqa: BLE001
            return {"engines": [], "error": str(error)}
