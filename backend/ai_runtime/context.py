"""
AI Runtime — Context Manager (conversations + memory).

Two concerns, unified behind `ContextManager`:

  • ConversationContext — bounded multi-turn chat history keyed by
    `conversation_id`. Kept in-memory for now (upgrade path: swap the
    backing store without touching consumers).

  • MemoryContext — long-term key/value memory keyed by
    `memory_scope`. Persisted in Mongo when a `MONGO_URL`+`DB_NAME` is
    available, else in-process only. Memory items may carry tags for
    later retrieval.

Both stores are optional at call time. Nothing about the runtime forces
their use — services opt in as they migrate.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .contracts import Message, MessageRole


# ── Conversation ────────────────────────────────────────────────────────────
@dataclass
class ConversationTurn:
    role: MessageRole
    content: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    tool_call_id: Optional[str] = None
    name: Optional[str] = None


class ConversationContext:
    """Bounded, thread-safe in-memory chat history per conversation_id."""

    def __init__(self, *, max_turns: int = 40):
        self._store: Dict[str, List[ConversationTurn]] = {}
        self._max_turns = max(2, int(max_turns))
        self._lock = threading.Lock()

    def _bounded(self, turns: List[ConversationTurn]) -> List[ConversationTurn]:
        if len(turns) <= self._max_turns:
            return turns
        # Preserve any leading system messages, drop oldest non-system turns.
        systems = [t for t in turns if t.role == MessageRole.SYSTEM]
        others = [t for t in turns if t.role != MessageRole.SYSTEM]
        keep = self._max_turns - len(systems)
        return systems + others[-max(0, keep):]

    def append(self, conversation_id: str, messages: List[Message]) -> None:
        if not conversation_id or not messages:
            return
        with self._lock:
            existing = self._store.setdefault(conversation_id, [])
            for msg in messages:
                existing.append(ConversationTurn(
                    role=msg.role,
                    content=msg.content,
                    tool_call_id=msg.tool_call_id,
                    name=msg.name,
                ))
            self._store[conversation_id] = self._bounded(existing)

    def history(self, conversation_id: str) -> List[Message]:
        with self._lock:
            turns = list(self._store.get(conversation_id, []))
        return [
            Message(role=t.role, content=t.content, tool_call_id=t.tool_call_id, name=t.name)
            for t in turns
        ]

    def reset(self, conversation_id: str) -> None:
        with self._lock:
            self._store.pop(conversation_id, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def size(self, conversation_id: str) -> int:
        with self._lock:
            return len(self._store.get(conversation_id, []))


# ── Memory ─────────────────────────────────────────────────────────────────
@dataclass
class MemoryItem:
    scope: str
    key: str
    value: Any
    tags: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class MemoryContext:
    """
    Long-term key/value memory. Uses Mongo when connectable, else in-memory.
    A single instance is safe to share across threads.
    """

    _COLLECTION = "ai_runtime_memory"

    def __init__(self, *, mongo_url: Optional[str] = None, db_name: Optional[str] = None):
        self._mongo_url = mongo_url or os.environ.get("MONGO_URL")
        self._db_name = db_name or os.environ.get("DB_NAME")
        self._store: Dict[str, Dict[str, MemoryItem]] = {}
        self._lock = threading.Lock()
        self._client = None
        self._collection = None
        self._connect()

    def _connect(self) -> None:
        if not self._mongo_url or not self._db_name:
            return
        try:
            from pymongo import ASCENDING, MongoClient  # noqa: WPS433 — optional
            client = MongoClient(self._mongo_url, serverSelectionTimeoutMS=1500)
            client.admin.command("ping")
            self._client = client
            self._collection = client[self._db_name][self._COLLECTION]
            self._collection.create_index([("scope", ASCENDING), ("key", ASCENDING)], unique=True)
        except Exception:  # noqa: BLE001 — fall back silently
            self._client = None
            self._collection = None

    @property
    def persistent(self) -> bool:
        return self._collection is not None

    def put(self, scope: str, key: str, value: Any, *, tags: Optional[List[str]] = None) -> MemoryItem:
        now = datetime.now(timezone.utc)
        item = MemoryItem(scope=scope, key=key, value=value, tags=list(tags or []), created_at=now, updated_at=now)
        if self._collection is not None:
            try:
                document = {
                    "scope": scope, "key": key, "value": value,
                    "tags": list(tags or []),
                    "created_at": now.isoformat(),
                    "updated_at": now.isoformat(),
                }
                self._collection.update_one(
                    {"scope": scope, "key": key},
                    {"$set": document, "$setOnInsert": {"created_at": now.isoformat()}},
                    upsert=True,
                )
                return item
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._store.setdefault(scope, {})[key] = item
        return item

    def get(self, scope: str, key: str) -> Optional[MemoryItem]:
        if self._collection is not None:
            try:
                document = self._collection.find_one({"scope": scope, "key": key}, {"_id": 0})
                if document:
                    return MemoryItem(
                        scope=document["scope"], key=document["key"], value=document["value"],
                        tags=list(document.get("tags") or []),
                        created_at=datetime.fromisoformat(document["created_at"]),
                        updated_at=datetime.fromisoformat(document["updated_at"]),
                    )
                return None
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            return self._store.get(scope, {}).get(key)

    def search(self, scope: str, *, tag: Optional[str] = None, limit: int = 50) -> List[MemoryItem]:
        if self._collection is not None:
            try:
                query: Dict[str, Any] = {"scope": scope}
                if tag:
                    query["tags"] = tag
                cursor = self._collection.find(query, {"_id": 0}).limit(max(1, int(limit)))
                results: List[MemoryItem] = []
                for document in cursor:
                    results.append(MemoryItem(
                        scope=document["scope"], key=document["key"], value=document["value"],
                        tags=list(document.get("tags") or []),
                        created_at=datetime.fromisoformat(document["created_at"]),
                        updated_at=datetime.fromisoformat(document["updated_at"]),
                    ))
                return results
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            items = list(self._store.get(scope, {}).values())
        if tag:
            items = [item for item in items if tag in item.tags]
        return items[: max(1, limit)]

    def delete(self, scope: str, key: str) -> None:
        if self._collection is not None:
            try:
                self._collection.delete_one({"scope": scope, "key": key})
                return
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self._store.get(scope, {}).pop(key, None)


# ── Context Manager (facade) ───────────────────────────────────────────────
class ContextManager:
    """
    Facade combining conversation + memory + system-context assembly.

    `assemble_messages()` builds the final message list for a chat request
    from three ordered sources:
        1. Base template messages (system + user).
        2. Prior conversation history (if conversation_id given).
        3. Relevant memory snippets (if memory_scope given).
    """

    def __init__(
        self,
        *,
        conversations: Optional[ConversationContext] = None,
        memory: Optional[MemoryContext] = None,
    ):
        self.conversations = conversations or ConversationContext()
        self.memory = memory or MemoryContext()

    def assemble_messages(
        self,
        base_messages: List[Message],
        *,
        conversation_id: Optional[str] = None,
        memory_scope: Optional[str] = None,
        memory_tags: Optional[List[str]] = None,
    ) -> List[Message]:
        assembled: List[Message] = []
        # 1. system messages first
        system_messages = [m for m in base_messages if m.role == MessageRole.SYSTEM]
        assembled.extend(system_messages)
        # 2. memory as an additional system context (if any)
        if memory_scope:
            items = self.memory.search(memory_scope, tag=memory_tags[0] if memory_tags else None)
            if items:
                lines = [f"- {item.key}: {item.value}" for item in items]
                assembled.append(Message(
                    role=MessageRole.SYSTEM,
                    content="سياق الذاكرة (Long-term memory):\n" + "\n".join(lines),
                ))
        # 3. conversation history
        if conversation_id:
            assembled.extend(self.conversations.history(conversation_id))
        # 4. non-system base messages last (the actual current turn)
        assembled.extend([m for m in base_messages if m.role != MessageRole.SYSTEM])
        return assembled

    def record_turn(
        self,
        conversation_id: Optional[str],
        request_messages: List[Message],
        response_content: str,
    ) -> None:
        if not conversation_id:
            return
        history_delta = [m for m in request_messages if m.role != MessageRole.SYSTEM]
        history_delta.append(Message(role=MessageRole.ASSISTANT, content=response_content))
        self.conversations.append(conversation_id, history_delta)
