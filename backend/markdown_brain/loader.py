"""
Markdown-Driven Brain — Knowledge Loader.

Generic replacement for the CompanyBrain-specific loader. Reads a spec
markdown file from `knowledge/brains/` (configurable) and every
supporting document it declares. Supports three kinds of source
references:

  · `knowledge/<dir>/<name>.md` — resolved relative to project root
  · `<name>.md` alone           — resolved relative to a caller-supplied
                                  fallback directory (`spec_dir` sibling)
  · `default_supporting_paths`  — explicit paths passed by the caller

Loading is read-only. Missing files are recorded, never raised.
Path escapes outside the project root are rejected.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


# ── document reference patterns ──────────────────────────────────────────
_MD_PATH_RE = re.compile(r"(knowledge/[A-Za-z0-9_\-/]+\.md)")
_MD_FILENAME_RE = re.compile(r"([A-Za-z0-9_\-]+\.md)")

# We look for supporting sources under either of these headers.
_SOURCES_HEADERS = (
    "المراجع الأساسية",
    "المرجع الأساسي",
    "مصادر المعرفة",
    "المراجع المساندة",
    "المراجع",
)


@dataclass(frozen=True)
class LoadedDocument:
    """One markdown document held in memory."""
    key: str
    filename: str
    path: str
    content: str
    size_bytes: int
    loaded_at: datetime
    role: str = "supporting"  # "spec" | "supporting"


@dataclass
class KnowledgeBundle:
    """Everything the loader produced for a single brain."""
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
            "spec": {"key": self.spec.key, "filename": self.spec.filename,
                     "path": self.spec.path, "size_bytes": self.spec.size_bytes},
            "documents": [
                {"key": d.key, "filename": d.filename, "path": d.path,
                 "size_bytes": d.size_bytes, "role": d.role}
                for d in self.documents
            ],
            "missing": list(self.missing),
            "loaded_at": self.loaded_at.isoformat(),
        }


class MarkdownKnowledgeLoaderError(RuntimeError):
    pass


class MarkdownKnowledgeLoader:
    """
    Generic markdown-brain knowledge loader.

    Parameters
    ----------
    spec_filename : str
        Filename of the brain spec inside `spec_dir`, e.g. `customer-brain.md`.
    project_root : Path | None
        Project root against which relative paths are resolved (default `/app`).
    spec_dir : Path
        Directory that holds brain spec files (default `knowledge/brains`).
    default_supporting_paths : list[str]
        Additional supporting document paths always attempted. Each entry
        may be either a full `knowledge/…/foo.md` path (relative to
        project root) or a bare `foo.md` filename (resolved in the same
        directory as previously seen full paths).
    """

    def __init__(
        self,
        *,
        spec_filename: str,
        project_root: Optional[Path] = None,
        spec_dir: Path = Path("knowledge/brains"),
        default_supporting_paths: Optional[List[str]] = None,
    ) -> None:
        self._project_root = Path(project_root or Path("/app")).resolve()
        self._spec_dir = spec_dir
        self._spec_filename = spec_filename
        self._default_supporting = list(default_supporting_paths or [])

    # ── introspection ──
    @property
    def project_root(self) -> Path:
        return self._project_root

    @property
    def spec_path(self) -> Path:
        return (self._project_root / self._spec_dir / self._spec_filename).resolve()

    # ── main entry point ──
    def load(self) -> KnowledgeBundle:
        spec_doc = self._load_spec()
        references = self._resolve_supporting_references(spec_doc.content)
        documents: List[LoadedDocument] = []
        missing: List[str] = []
        seen_paths: set[str] = set()
        for ref in references:
            resolved = self._resolve_reference(ref)
            if resolved is None:
                missing.append(ref)
                continue
            path_key = str(resolved)
            if path_key in seen_paths:
                continue
            seen_paths.add(path_key)
            doc = self._load_supporting(resolved)
            if doc is None:
                missing.append(ref)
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
            raise MarkdownKnowledgeLoaderError(
                f"brain spec not found: {path}"
            )
        raw = path.read_text(encoding="utf-8")
        return LoadedDocument(
            key=_derive_key(path.name),
            filename=path.name,
            path=str(path),
            content=raw,
            size_bytes=len(raw.encode("utf-8")),
            loaded_at=datetime.now(timezone.utc),
            role="spec",
        )

    def _resolve_supporting_references(self, spec_text: str) -> List[str]:
        """
        Extract markdown references from the spec body plus caller defaults.
        Preserves order, drops duplicates.
        """
        declared_full: List[str] = []
        declared_bare: List[str] = []
        window = _sources_window(spec_text)
        if window:
            declared_full = _MD_PATH_RE.findall(window)
            # bare filenames (`foo.md`) that are not part of a full path
            for m in _MD_FILENAME_RE.findall(window):
                if not any(m in full for full in declared_full):
                    declared_bare.append(m)
        merged: List[str] = []
        seen: set[str] = set()
        for ref in list(self._default_supporting) + declared_full + declared_bare:
            if not ref or ref in seen:
                continue
            # Never load ourselves as our own supporting doc.
            if ref.endswith(self._spec_filename):
                continue
            seen.add(ref)
            merged.append(ref)
        return merged

    def _resolve_reference(self, ref: str) -> Optional[Path]:
        """Resolve a reference to an absolute path or None if invalid."""
        if ref.startswith("knowledge/"):
            candidate = (self._project_root / ref).resolve()
        else:
            # bare filename → search under `knowledge/company/` (backward
            # compatible with CompanyBrain's original behaviour) then
            # `knowledge/` root.
            candidates = [
                (self._project_root / "knowledge" / "company" / ref).resolve(),
                (self._project_root / "knowledge" / ref).resolve(),
            ]
            candidate = next((c for c in candidates if c.is_file()), candidates[0])
        # Reject path escapes outside project root.
        try:
            candidate.relative_to(self._project_root)
        except ValueError:
            return None
        return candidate

    def _load_supporting(self, path: Path) -> Optional[LoadedDocument]:
        if not path.is_file():
            return None
        raw = path.read_text(encoding="utf-8")
        return LoadedDocument(
            key=_derive_key(path.name),
            filename=path.name,
            path=str(path),
            content=raw,
            size_bytes=len(raw.encode("utf-8")),
            loaded_at=datetime.now(timezone.utc),
            role="supporting",
        )


# ── helpers ────────────────────────────────────────────────────────────────
def _derive_key(filename: str) -> str:
    return filename[:-3] if filename.endswith(".md") else filename


def _sources_window(text: str) -> str:
    """
    Return the text window that follows any of the well-known
    'sources' headers found in the spec. Falls back to the whole text
    if no header matches.
    """
    lowest_pos: Optional[int] = None
    for header in _SOURCES_HEADERS:
        idx = text.find(header)
        if idx == -1:
            continue
        if lowest_pos is None or idx < lowest_pos:
            lowest_pos = idx
    if lowest_pos is None:
        # If no header, still scan the beginning for path-shaped strings.
        return text[:4000]
    return text[lowest_pos: lowest_pos + 4000]
