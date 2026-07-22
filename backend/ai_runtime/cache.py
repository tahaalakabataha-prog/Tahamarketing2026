"""
AI Runtime — Response cache.

Simple, in-process LRU-with-TTL cache keyed by the semantic hash of a
request. Bypassable per-request via `bypass_cache=True`. Not sharded, not
distributed — that is a deliberate v1 choice; a Redis-backed cache can
implement the same `ResponseCache` interface later.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

from .contracts import ChatRequest, ChatResponse


def _serialize_for_hash(request: ChatRequest) -> str:
    """Canonical JSON form of the parts that identify a semantic request."""
    payload = {
        "provider": request.provider,
        "model": request.model,
        "temperature": request.temperature,
        "max_tokens": request.max_tokens,
        "top_p": request.top_p,
        "response_format": request.response_format,
        "json_schema": request.json_schema,
        "tools": [t.model_dump() for t in request.tools],
        "tool_choice": request.tool_choice,
        "messages": [m.model_dump(exclude_none=True) for m in request.messages],
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)


def compute_cache_key(request: ChatRequest) -> str:
    if request.cache_key:
        return request.cache_key
    return hashlib.sha256(_serialize_for_hash(request).encode("utf-8")).hexdigest()


class ResponseCache:
    def __init__(self, *, max_entries: int = 512, ttl_seconds: int = 900, enabled: bool = True):
        self._store: "OrderedDict[str, Tuple[float, ChatResponse]]" = OrderedDict()
        self._max_entries = max(1, int(max_entries))
        self._ttl_seconds = max(1, int(ttl_seconds))
        self._enabled = bool(enabled)
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    # ── introspection ──
    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, value: bool) -> None:
        with self._lock:
            self._enabled = bool(value)
            if not self._enabled:
                self._store.clear()

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            return {
                "enabled": self._enabled,
                "entries": len(self._store),
                "max_entries": self._max_entries,
                "ttl_seconds": self._ttl_seconds,
                "hits": self._hits,
                "misses": self._misses,
                "hit_ratio": round(self._hits / total, 4) if total else 0.0,
            }

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    # ── core ──
    def get(self, request: ChatRequest) -> Optional[ChatResponse]:
        if not self._enabled or request.bypass_cache or request.stream:
            return None
        key = compute_cache_key(request)
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            timestamp, response = entry
            if (time.time() - timestamp) > self._ttl_seconds:
                self._store.pop(key, None)
                self._misses += 1
                return None
            # LRU refresh
            self._store.move_to_end(key)
            self._hits += 1
            cached = response.model_copy(update={"cached": True})
            return cached

    def put(self, request: ChatRequest, response: ChatResponse) -> None:
        if not self._enabled or request.bypass_cache or request.stream:
            return
        if response.error:  # never cache failures
            return
        key = compute_cache_key(request)
        with self._lock:
            self._store[key] = (time.time(), response.model_copy(update={"cached": False}))
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)
