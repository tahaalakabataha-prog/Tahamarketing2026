from abc import ABC, abstractmethod
from pathlib import Path
from typing import List


class KnowledgeRepository(ABC):
    @abstractmethod
    def list_paths(self) -> List[str]:
        raise NotImplementedError

    @abstractmethod
    def read_text(self, relative_path: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def write_text(self, relative_path: str, content: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def delete(self, relative_path: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def last_updated(self, relative_path: str) -> str:
        raise NotImplementedError


class FileKnowledgeRepository(KnowledgeRepository):
    def __init__(self, app_root: Path):
        self.app_root = app_root
        self.knowledge_root = app_root / "knowledge"

    def list_paths(self) -> List[str]:
        return sorted(path.relative_to(self.app_root).as_posix() for path in self.knowledge_root.rglob("*.md"))

    def read_text(self, relative_path: str) -> str:
        return (self.app_root / relative_path).read_text(encoding="utf-8")

    def write_text(self, relative_path: str, content: str) -> str:
        target = self.app_root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return relative_path

    def delete(self, relative_path: str) -> None:
        target = self.app_root / relative_path
        if target.exists():
            target.unlink()

    def last_updated(self, relative_path: str) -> str:
        return (self.app_root / relative_path).stat().st_mtime_ns.__str__()