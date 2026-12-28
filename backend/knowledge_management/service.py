import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.knowledge_service import KnowledgeService
from knowledge_management.models import (
    KnowledgeArchiveRequest,
    KnowledgeCollectionResponse,
    KnowledgeDiagnosticsResponse,
    KnowledgeItem,
    KnowledgeSearchRequest,
    KnowledgeSystemSyncResponse,
    KnowledgeUpsertRequest,
)
from knowledge_management.repository import FileKnowledgeRepository, KnowledgeRepository
from task_intelligence.capability_mapper import CapabilityMapper


class KnowledgeManagementService:
    def __init__(self, app_root: Path, core_engine: CoreIntelligenceEngine, repository: KnowledgeRepository | None = None):
        self.app_root = app_root
        self.repository = repository or FileKnowledgeRepository(app_root)
        self.core_engine = core_engine
        self.capability_mapper = CapabilityMapper()

    def list_items(self) -> KnowledgeCollectionResponse:
        items = self._build_items()
        return KnowledgeCollectionResponse(
            items=items,
            summary={
                "total": len(items),
                "active": len([item for item in items if item.status == "active"]),
                "archived": len([item for item in items if item.status == "archived"]),
                "duplicates": len([item for item in items if item.duplicate_paths]),
                "conflicts": len([item for item in items if item.conflict_paths]),
                "orphans": len([item for item in items if item.is_orphan]),
            },
        )

    def search_items(self, payload: KnowledgeSearchRequest) -> KnowledgeCollectionResponse:
        items = self._build_items()
        query = payload.query.strip().lower()
        filtered = []
        for item in items:
            haystack = f"{item.title} {item.path} {item.body} {' '.join(item.tags)}".lower()
            if query and query not in haystack:
                continue
            if payload.category and item.category != payload.category:
                continue
            if payload.status and item.status != payload.status:
                continue
            filtered.append(item)
        return KnowledgeCollectionResponse(items=filtered, summary={"total": len(filtered)})

    def get_item(self, item_id: str) -> KnowledgeItem:
        for item in self._build_items():
            if item.item_id == item_id:
                return item
        raise ValueError("Knowledge item not found")

    def create_item(self, payload: KnowledgeUpsertRequest) -> KnowledgeItem:
        relative_path = self._normalize_path(payload.path, payload.category)
        if relative_path in self.repository.list_paths():
            raise ValueError("Knowledge path already exists")
        self.repository.write_text(relative_path, self._serialize_markdown(payload))
        self._refresh_dependencies()
        return self._item_by_path(relative_path)

    def update_item(self, item_id: str, payload: KnowledgeUpsertRequest) -> KnowledgeItem:
        current = self.get_item(item_id)
        target_path = self._normalize_path(payload.path, payload.category)
        if target_path != current.path and target_path in self.repository.list_paths():
            raise ValueError("Knowledge path already exists")
        content = self._serialize_markdown(payload)
        if target_path != current.path:
            move = getattr(self.repository, "move_text", None)
            if move is not None:
                move(current.path, target_path, content)
            else:
                self.repository.write_text(target_path, content)
                self.repository.delete(current.path)
        else:
            self.repository.write_text(target_path, content)
        self._refresh_dependencies()
        return self._item_by_path(target_path)

    def delete_item(self, item_id: str) -> Dict[str, Any]:
        current = self.get_item(item_id)
        self.repository.delete(current.path)
        self._refresh_dependencies()
        return {"deleted": True, "path": current.path}

    def archive_item(self, item_id: str, payload: KnowledgeArchiveRequest) -> KnowledgeItem:
        current = self.get_item(item_id)
        updated = KnowledgeUpsertRequest(
            path=current.path,
            title=current.title,
            category=current.category,
            body=current.body,
            tags=current.tags,
            status=payload.status,
        )
        self.repository.write_text(current.path, self._serialize_markdown(updated))
        self._refresh_dependencies()
        return self._item_by_path(current.path)

    def diagnostics(self) -> KnowledgeDiagnosticsResponse:
        items = self._build_items()
        return KnowledgeDiagnosticsResponse(
            duplicates=[{"path": item.path, "duplicates": item.duplicate_paths} for item in items if item.duplicate_paths],
            conflicts=[{"path": item.path, "conflicts": item.conflict_paths} for item in items if item.conflict_paths],
            orphan_items=[{"path": item.path, "title": item.title} for item in items if item.is_orphan],
        )

    def system_sync(self) -> KnowledgeSystemSyncResponse:
        catalog = self.core_engine.catalog()
        capability_map = self.capability_mapper.list_capabilities()
        items = self._build_items()
        linked_paths = {path for item in items for path in item.references}
        return KnowledgeSystemSyncResponse(
            catalog={
                "knowledge_files": catalog.get("knowledge_files", []),
                "engines": catalog.get("engines", []),
            },
            task_intelligence={
                "capabilities": [item.model_dump() for item in capability_map],
                "linked_knowledge_paths": sorted({item.path for item in items if item.linked_engines}),
            },
            reasoning={
                "searchable_items": len(items),
                "duplicate_candidates": len([item for item in items if item.duplicate_paths]),
                "conflict_candidates": len([item for item in items if item.conflict_paths]),
            },
            business_process={
                "knowledge_sensitive_processes": [
                    "customer_analysis_process",
                    "market_analysis_process",
                    "recommendation_process",
                    "growth_workflow_process",
                ],
                "orphan_paths": sorted({item.path for item in items if item.is_orphan}),
                "referenced_paths": sorted(linked_paths),
            },
        )

    def _refresh_dependencies(self) -> None:
        self.core_engine.knowledge_service = KnowledgeService(self.app_root)
        self.core_engine.registry = self.core_engine.registry.__class__(self.core_engine.knowledge_service)
        self.core_engine.router = self.core_engine.router.__class__(self.core_engine.registry)

    def _build_items(self) -> List[KnowledgeItem]:
        paths = self.repository.list_paths()
        engine_catalog = self.core_engine.catalog().get("engines", [])
        linked_map = self._linked_engines_map(engine_catalog)
        basename_groups = self._group_by_basename(paths)
        title_groups: Dict[str, List[str]] = {}
        body_groups: Dict[str, List[str]] = {}
        parsed = {path: self._parse_markdown(path) for path in paths}
        for path, data in parsed.items():
            title_groups.setdefault(self._normalize(data["title"]), []).append(path)
            body_groups.setdefault(self._hash_body(data["body"]), []).append(path)

        items: List[KnowledgeItem] = []
        for path in paths:
            data = parsed[path]
            basename_duplicates = [candidate for candidate in basename_groups.get(Path(path).name, []) if candidate != path]
            content_duplicates = [candidate for candidate in body_groups.get(self._hash_body(data["body"]), []) if candidate != path]
            conflicts = [candidate for candidate in title_groups.get(self._normalize(data["title"]), []) if candidate != path and self._hash_body(parsed[candidate]["body"]) != self._hash_body(data["body"])]
            references = self._extract_references(data["body"])
            items.append(
                KnowledgeItem(
                    item_id=self._item_id(path),
                    path=path,
                    title=data["title"],
                    category=data["category"],
                    body=data["body"],
                    status=data["status"],
                    tags=data["tags"],
                    references=references,
                    linked_engines=linked_map.get(path, []),
                    duplicate_paths=sorted(set(basename_duplicates + content_duplicates)),
                    conflict_paths=sorted(set(conflicts)),
                    is_orphan=not linked_map.get(path) and not references,
                    last_updated_at=self._format_timestamp(self.repository.last_updated(path)),
                )
            )
        return items

    def _item_by_path(self, path: str) -> KnowledgeItem:
        return next(item for item in self._build_items() if item.path == path)

    def _normalize_path(self, path: str, category: str) -> str:
        clean = path.strip().replace("\\", "/")
        if clean.startswith("knowledge/"):
            if ".." in Path(clean).parts or Path(clean).is_absolute() or not clean.endswith(".md"):
                raise ValueError("Invalid knowledge path")
            return clean
        basename = clean if clean.endswith(".md") else f"{clean}.md"
        category_slug = self._slug(category or "knowledge")
        return f"knowledge/{category_slug}/{Path(basename).name}"

    def _serialize_markdown(self, payload: KnowledgeUpsertRequest) -> str:
        tags = ", ".join(payload.tags)
        return "\n".join(
            [
                Path(payload.path).name,
                "",
                payload.title,
                "",
                f"category: {payload.category}",
                f"status: {payload.status}",
                f"tags: {tags}",
                f"updated_at: {datetime.now(timezone.utc).isoformat()}",
                "",
                "---",
                "",
                payload.body.strip(),
                "",
            ]
        )

    def _parse_markdown(self, path: str) -> Dict[str, Any]:
        text = self.repository.read_text(path)
        lines = text.splitlines()
        non_empty = [line.strip() for line in lines if line.strip()]
        title = non_empty[1] if len(non_empty) > 1 and non_empty[0] == Path(path).name else (non_empty[0] if non_empty else Path(path).name)
        category_match = re.search(r"^category:\s*(.+)$", text, re.MULTILINE)
        status_match = re.search(r"^status:\s*(.+)$", text, re.MULTILINE)
        tags_match = re.search(r"^tags:\s*(.*)$", text, re.MULTILINE)
        body = re.split(r"^\s*---\s*$", text, maxsplit=1, flags=re.MULTILINE)[1].strip() if re.search(r"^\s*---\s*$", text, re.MULTILINE) else text.strip()
        return {
            "title": title,
            "category": (category_match.group(1).strip() if category_match else (Path(path).parts[1] if len(Path(path).parts) > 1 else "knowledge")),
            "status": status_match.group(1).strip() if status_match else "active",
            "tags": [item.strip() for item in (tags_match.group(1) if tags_match else "").split(",") if item.strip()],
            "body": body,
        }

    def _extract_references(self, body: str) -> List[str]:
        matches = re.findall(r"knowledge/[\w\-./]+\.md", body)
        return sorted(set(matches))

    def _linked_engines_map(self, engines: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        linked: Dict[str, List[str]] = {}
        for engine in engines:
            for knowledge_file in engine.get("knowledge_files", []):
                linked.setdefault(knowledge_file, []).append(engine.get("engine_id", ""))
        return linked

    def _group_by_basename(self, paths: List[str]) -> Dict[str, List[str]]:
        grouped: Dict[str, List[str]] = {}
        for path in paths:
            grouped.setdefault(Path(path).name, []).append(path)
        return grouped

    def _hash_body(self, body: str) -> str:
        return hashlib.md5(self._normalize(body).encode("utf-8")).hexdigest()

    def _normalize(self, text: str) -> str:
        return re.sub(r"\s+", " ", text.lower().replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")).strip()

    def _item_id(self, path: str) -> str:
        return hashlib.md5(path.encode("utf-8")).hexdigest()

    def _slug(self, value: str) -> str:
        return re.sub(r"[^a-z0-9\-]+", "-", value.lower()).strip("-") or "knowledge"

    def _format_timestamp(self, raw_value: str) -> str:
        try:
            return datetime.fromtimestamp(int(raw_value) / 1_000_000_000, tz=timezone.utc).isoformat()
        except Exception:
            return datetime.now(timezone.utc).isoformat()