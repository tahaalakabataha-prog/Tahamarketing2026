"""
Company Brain — Knowledge Loader.

Loads the brain-defining markdown file plus every supporting document
it declares. Loading is read-only: files are opened, decoded and cached
in memory; nothing is ever written back to disk.

Sources resolved by the loader:
  · `knowledge/brains/company-brain.md`          — the brain spec (mandatory)
  · Any file the brain spec lists under `مصادر المعرفة` inside
    `knowledge/company/`, e.g. `company-profile.md`, `services-catalog.md`,
    `brand-voice.md`, `pricing-policy.md`, `quality-policy.md`, etc.

Missing supporting files are tolerated (skipped with a note) so the
brain stays operational even before every document exists on disk.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


DEFAULT_BRAIN_DOC = Path("knowledge/brains/company-brain.md")
COMPANY_KNOWLEDGE_DIR = Path("knowledge/company")

# Files referenced by the brain spec that we always attempt to load when
# they exist. Additional filenames discovered inside the brain document
# under the "مصادر المعرفة" section are added dynamically.
DEFAULT_SUPPORTING_FILES: List[str] = [
    "company-profile.md",
    "services-catalog.md",
    "brand-voice.md",
    "pricing-policy.md",
    "quality-policy.md",
    "company-story.md",
]

# Section header inside the brain doc that lists supporting sources.
_SOURCES_HEADER_RE = re.compile(r"^\s*3\.\s*مصادر\s+المعرفة", re.MULTILINE)
_MD_FILE_RE = re.compile(r"([A-Za-z0-9_\-]+\.md)")


@dataclass(frozen=True)
class LoadedDocument:
    """A single markdown document held in memory."""

    key: str                # stable identifier, e.g. "company-profile"
    filename: str           # basename on disk
    path: str               # absolute path
    content: str            # full utf-8 text
    size_bytes: int         # bytes
    loaded_at: datetime     # timestamp
    role: str = "supporting"  # "spec" | "supporting"


@dataclass
class KnowledgeBundle:
    """Immutable bundle returned by the loader."""

    project_root: Path
    spec: LoadedDocument
    documents: List[LoadedDocument] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    loaded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def all_documents(self) -> List[LoadedDocument]:
        return [self.spec] + list(self.documents)

    def by_key(self, key: str) -> Optional[LoadedDocument]:
        for doc in self.all_documents:
            if doc.key == key:
                return doc
        return None

    def summary(self) -> Dict[str, object]:
        return {
            "project_root": str(self.project_root),
            "spec": {"key": self.spec.key, "path": self.spec.path,
                     "size_bytes": self.spec.size_bytes},
            "documents": [
                {"key": d.key, "path": d.path, "size_bytes": d.size_bytes}
                for d in self.documents
            ],
            "missing": list(self.missing),
            "loaded_at": self.loaded_at.isoformat(),
        }


class CompanyKnowledgeLoaderError(RuntimeError):
    pass


class CompanyKnowledgeLoader:
    """Load & cache company knowledge documents from disk."""

    def __init__(
        self,
        *,
        project_root: Optional[Path] = None,
        spec_path: Path = DEFAULT_BRAIN_DOC,
        knowledge_dir: Path = COMPANY_KNOWLEDGE_DIR,
        supporting_files: Optional[List[str]] = None,
    ) -> None:
        self._project_root = Path(project_root or Path("/app")).resolve()
        self._spec_relative = spec_path
        self._knowledge_dir = knowledge_dir
        self._supporting = list(supporting_files or DEFAULT_SUPPORTING_FILES)

    @property
    def project_root(self) -> Path:
        return self._project_root

    @property
    def spec_path(self) -> Path:
        return (self._project_root / self._spec_relative).resolve()

    @property
    def knowledge_dir(self) -> Path:
        return (self._project_root / self._knowledge_dir).resolve()

    # ── public API ──
    def load(self) -> KnowledgeBundle:
        spec_doc = self._load_spec()
        supporting_filenames = self._resolve_supporting_filenames(spec_doc.content)
        documents: List[LoadedDocument] = []
        missing: List[str] = []
        for filename in supporting_filenames:
            doc = self._load_supporting(filename)
            if doc is None:
                missing.append(filename)
            else:
                documents.append(doc)
        return KnowledgeBundle(
            project_root=self._project_root,
            spec=spec_doc,
            documents=documents,
            missing=missing,
        )

    # ── internals ──
    def _load_spec(self) -> LoadedDocument:
        path = self.spec_path
        if not path.is_file():
            raise CompanyKnowledgeLoaderError(
                f"company brain spec not found: {path}"
            )
        raw = path.read_text(encoding="utf-8")
        return LoadedDocument(
            key="company-brain",
            filename=path.name,
            path=str(path),
            content=raw,
            size_bytes=len(raw.encode("utf-8")),
            loaded_at=datetime.now(timezone.utc),
            role="spec",
        )

    def _load_supporting(self, filename: str) -> Optional[LoadedDocument]:
        candidate = (self.knowledge_dir / filename).resolve()
        # Reject path escapes.
        try:
            candidate.relative_to(self.knowledge_dir)
        except ValueError:
            return None
        if not candidate.is_file():
            return None
        raw = candidate.read_text(encoding="utf-8")
        key = filename[:-3] if filename.endswith(".md") else filename
        return LoadedDocument(
            key=key,
            filename=filename,
            path=str(candidate),
            content=raw,
            size_bytes=len(raw.encode("utf-8")),
            loaded_at=datetime.now(timezone.utc),
            role="supporting",
        )

    def _resolve_supporting_filenames(self, spec_text: str) -> List[str]:
        """
        Merge the hard-coded default supporting set with anything the
        spec doc explicitly declares under its "مصادر المعرفة" section.
        Order is preserved; duplicates are removed.
        """
        declared: List[str] = []
        m = _SOURCES_HEADER_RE.search(spec_text)
        if m:
            # Take up to ~40 lines after the header to look for md filenames.
            tail = spec_text[m.end(): m.end() + 4000]
            declared = _MD_FILE_RE.findall(tail)
        merged: List[str] = []
        seen: set[str] = set()
        for name in declared + self._supporting:
            if not name or name in seen:
                continue
            seen.add(name)
            merged.append(name)
        return merged
