from typing import Any, Dict, List

from pydantic import BaseModel, Field


class KnowledgeItem(BaseModel):
    item_id: str
    path: str
    title: str
    category: str
    body: str
    status: str
    tags: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)
    linked_engines: List[str] = Field(default_factory=list)
    duplicate_paths: List[str] = Field(default_factory=list)
    conflict_paths: List[str] = Field(default_factory=list)
    is_orphan: bool = False
    last_updated_at: str
    updated_by_system: str = "knowledge_management"


class KnowledgeCollectionResponse(BaseModel):
    items: List[KnowledgeItem] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeUpsertRequest(BaseModel):
    path: str
    title: str
    category: str
    body: str
    tags: List[str] = Field(default_factory=list)
    status: str = "active"


class KnowledgeArchiveRequest(BaseModel):
    status: str = Field(default="archived")


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(default="")
    category: str | None = None
    status: str | None = None


class KnowledgeDiagnosticsResponse(BaseModel):
    duplicates: List[Dict[str, Any]] = Field(default_factory=list)
    conflicts: List[Dict[str, Any]] = Field(default_factory=list)
    orphan_items: List[Dict[str, Any]] = Field(default_factory=list)


class KnowledgeSystemSyncResponse(BaseModel):
    catalog: Dict[str, Any]
    task_intelligence: Dict[str, Any]
    reasoning: Dict[str, Any]
    business_process: Dict[str, Any]