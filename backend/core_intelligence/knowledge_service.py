import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List


PREFERRED_BASENAME_PATHS = {
    "company-profile.md": "knowledge/company/company-profile.md",
    "services-catalog.md": "knowledge/services/services-catalog.md",
    "target-customers.md": "knowledge/market/target-customers.md",
    "competitors.md": "knowledge/market/competitors.md",
    "seasons.md": "knowledge/market/seasons.md",
    "master-system-prompt.md": "knowledge/agent/master-system-prompt.md",
}


class KnowledgeService:
    def __init__(self, app_root: Path):
        self.app_root = app_root
        self.knowledge_root = app_root / "knowledge"
        self._files = sorted(self.knowledge_root.rglob("*.md"))
        self._relative_files = [self._to_relative(path) for path in self._files]
        self._by_basename = self._build_basename_index()

    def _to_relative(self, path: Path) -> str:
        return path.relative_to(self.app_root).as_posix()

    def _build_basename_index(self) -> Dict[str, List[str]]:
        index: Dict[str, List[str]] = {}
        for rel_path in self._relative_files:
            index.setdefault(Path(rel_path).name, []).append(rel_path)
        return index

    def list_markdown_files(self) -> List[str]:
        return list(self._relative_files)

    def refresh_index(self) -> None:
        self.read_text.cache_clear()
        self._files = sorted(self.knowledge_root.rglob("*.md"))
        self._relative_files = [self._to_relative(path) for path in self._files]
        self._by_basename = self._build_basename_index()

    def resolve_reference(self, reference: str) -> List[str]:
        ref = reference.strip().strip("|").strip("-*")
        if not ref.endswith(".md"):
            return []

        if ref in self._relative_files:
            return [ref]

        basename = Path(ref).name
        preferred = PREFERRED_BASENAME_PATHS.get(basename)
        if preferred and preferred in self._relative_files:
            return [preferred]

        return self._by_basename.get(basename, [])

    @lru_cache(maxsize=128)
    def read_text(self, relative_path: str) -> str:
        return (self.app_root / relative_path).read_text(encoding="utf-8")

    def get_title(self, relative_path: str) -> str:
        lines = [line.strip() for line in self.read_text(relative_path).splitlines() if line.strip()]
        basename = Path(relative_path).name
        for line in lines:
            if line != basename:
                return line
        return basename

    def extract_referenced_files(self, source_file: str) -> List[str]:
        text = self.read_text(source_file)
        refs = re.findall(r"knowledge/[\w\-./]+\.md|[A-Za-z0-9_./\-]+\.md", text)
        resolved = {source_file}
        for ref in refs:
            resolved.update(self.resolve_reference(ref))
        return sorted(resolved)

    def split_sections(self, relative_path: str) -> List[Dict[str, str]]:
        text = self.read_text(relative_path)
        blocks = re.split(r"^\s*---\s*$", text, flags=re.MULTILINE)
        sections: List[Dict[str, str]] = []
        for block in blocks:
            clean = block.strip()
            if not clean:
                continue
            lines = [line.strip() for line in clean.splitlines() if line.strip()]
            if not lines:
                continue
            title = lines[0]
            if title == Path(relative_path).name and len(lines) > 1:
                title = lines[1]
            sections.append({"title": title, "body": clean, "source_file": relative_path})
        return sections

    def search_sections(self, query: str, file_paths: List[str], limit: int = 8) -> List[Dict[str, str]]:
        query_tokens = self._tokenize(query)
        ranked: List[Dict[str, str]] = []
        for file_path in file_paths:
            for section in self.split_sections(file_path):
                score = self._score(section["body"], query_tokens, file_path)
                if score > 0:
                    ranked.append(
                        {
                            "title": section["title"],
                            "source_file": file_path,
                            "score": score,
                            "excerpt": self._build_excerpt(section["body"], query_tokens),
                        }
                    )

        if not ranked:
            fallback_paths = file_paths[: max(1, min(3, len(file_paths)))]
            for file_path in fallback_paths:
                for section in self.split_sections(file_path)[:1]:
                    ranked.append(
                        {
                            "title": section["title"],
                            "source_file": file_path,
                            "score": 1,
                            "excerpt": self._build_excerpt(section["body"], query_tokens),
                        }
                    )

        ranked.sort(key=lambda item: (-int(item["score"]), item["source_file"], item["title"]))
        return ranked[:limit]

    def _score(self, text: str, query_tokens: List[str], file_path: str) -> int:
        haystack = text.lower()
        score = 0
        for token in query_tokens:
            if token in haystack:
                score += 3
            if token in file_path.lower():
                score += 1
        return score

    def _build_excerpt(self, text: str, query_tokens: List[str]) -> str:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for line in lines:
            lowered = line.lower()
            if any(token in lowered for token in query_tokens):
                return self._truncate(line)
        return self._truncate(" ".join(lines[:4]))

    def _truncate(self, text: str, size: int = 320) -> str:
        compact = re.sub(r"\s+", " ", text).strip()
        return compact if len(compact) <= size else compact[: size - 3] + "..."

    def _tokenize(self, text: str) -> List[str]:
        tokens = re.findall(r"[\w\u0600-\u06FF]{2,}", text.lower())
        seen = []
        for token in tokens:
            if token not in seen:
                seen.append(token)
        return seen
