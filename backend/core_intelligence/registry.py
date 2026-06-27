from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from .knowledge_service import KnowledgeService


INTENT_PROFILES: Dict[str, Dict[str, List[str]]] = {
    "company": {"keywords": ["شركة", "هوية", "رؤية", "رسالة", "خدمات", "قدرات", "تموضع"]},
    "customer": {"keywords": ["عميل", "عملاء", "شريحة", "احتياجات", "اعتراضات", "دوافع", "ميزانية"]},
    "market": {"keywords": ["سوق", "منافس", "منافسين", "فرصة", "موسم", "ترند", "تهديد"]},
    "sales": {"keywords": ["بيع", "مبيعات", "عرض", "صفقة", "إغلاق", "تحويل", "تأهيل"]},
    "content": {"keywords": ["محتوى", "منشور", "كابشن", "حملة", "نشر", "خطة", "hook"]},
    "video": {"keywords": ["فيديو", "صورة", "ريل", "مونتاج", "لقطات", "تحليل بصري"]},
}


DEPENDENCY_MAP: Dict[str, List[str]] = {
    "company": [],
    "customer": ["company"],
    "market": ["company", "customer"],
    "sales": ["company", "customer", "market"],
    "content": ["company", "customer", "market"],
    "video": ["company", "customer", "content", "market", "sales"],
}


@dataclass
class EngineDefinition:
    engine_id: str
    title: str
    category: str
    source_file: str
    dependencies: List[str]
    keywords: List[str]
    aliases: List[str]
    knowledge_files: List[str]


class EngineRegistry:
    def __init__(self, knowledge_service: KnowledgeService):
        self.knowledge_service = knowledge_service
        self._engines = self._discover_engines()

    def _discover_engines(self) -> Dict[str, EngineDefinition]:
        discovered: Dict[str, EngineDefinition] = {}
        for folder_name, category in (("brains", "brain"), ("engines", "engine")):
            base_folder = self.knowledge_service.knowledge_root / folder_name
            for path in sorted(base_folder.glob("*.md")):
                relative_path = path.relative_to(self.knowledge_service.app_root).as_posix()
                engine_id = self._derive_engine_id(path)
                title = self.knowledge_service.get_title(relative_path)
                profile = INTENT_PROFILES.get(engine_id, {})
                discovered[engine_id] = EngineDefinition(
                    engine_id=engine_id,
                    title=title,
                    category=category,
                    source_file=relative_path,
                    dependencies=DEPENDENCY_MAP.get(engine_id, []),
                    keywords=profile.get("keywords", []),
                    aliases=[engine_id, path.stem],
                    knowledge_files=self.knowledge_service.extract_referenced_files(relative_path),
                )
        return discovered

    def _derive_engine_id(self, path: Path) -> str:
        stem = path.stem
        stem = stem.replace("-brain", "")
        stem = stem.replace("-intelligence-engine", "")
        stem = stem.replace("-engine", "")
        return stem.replace("-", "_")

    def list_engines(self) -> List[EngineDefinition]:
        return list(self._engines.values())

    def get(self, engine_id: str) -> EngineDefinition | None:
        return self._engines.get(engine_id)

    def resolve_alias(self, value: str) -> str | None:
        normalized = value.strip().lower().replace("-", "_")
        for engine in self._engines.values():
            aliases = [alias.lower().replace("-", "_") for alias in engine.aliases]
            if normalized in aliases:
                return engine.engine_id
        return None