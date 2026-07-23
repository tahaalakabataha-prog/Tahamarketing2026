"""
Markdown-Driven Brain — Registration helpers.

One-line brain registration on top of the existing Brain Framework
(which mirrors registrations into Executive automatically).

Public entry points:
  · `register_brain_from_markdown(spec_filename, ...)`
        → builds a config from the catalogue (or uses the caller-supplied
          BrainConfig) and installs a `MarkdownDrivenBrain` into
          the framework's `BrainManager`.
  · `register_all_brains_from_directory(path)`
        → registers every catalogue entry whose spec file exists in
          `<path>` (default: `knowledge/brains`).
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from brain_framework import BrainManager, get_manager

from .brain import MarkdownDrivenBrain
from .catalog import KNOWN_BRAINS, catalog_config_for
from .config import BrainConfig


class RegistrationError(RuntimeError):
    pass


_lock = threading.Lock()
_registered: Dict[str, MarkdownDrivenBrain] = {}


def is_registered(brain_id: str) -> bool:
    with _lock:
        return brain_id in _registered


def default_registered_brains() -> List[MarkdownDrivenBrain]:
    with _lock:
        return list(_registered.values())


def register_brain_from_markdown(
    spec_filename: str,
    *,
    config: Optional[BrainConfig] = None,
    manager: Optional[BrainManager] = None,
    project_root: Optional[Path] = None,
    overwrite: bool = False,
) -> MarkdownDrivenBrain:
    """
    Register a single markdown-driven brain into the Brain Framework.

    If a `config` is provided it is used verbatim; otherwise the
    catalogue is consulted. Falls back to a minimal auto-config if the
    filename is unknown.
    """
    mgr = manager or get_manager()
    brain_config = config or catalog_config_for(spec_filename=spec_filename)
    if brain_config is None:
        brain_config = _synthesise_config(spec_filename)

    # Allow the caller to override the project root even for catalogue configs.
    if project_root is not None and brain_config.project_root != project_root:
        brain_config = _config_with_root(brain_config, project_root)

    existing = mgr.registry.get(brain_config.brain_id)
    if existing is not None and not overwrite:
        with _lock:
            if isinstance(existing, MarkdownDrivenBrain):
                _registered[brain_config.brain_id] = existing
        return existing  # type: ignore[return-value]

    brain = MarkdownDrivenBrain(brain_config)
    mgr.register(brain, overwrite=True, folder=str(brain_config.spec_dir))
    with _lock:
        _registered[brain_config.brain_id] = brain
    return brain


def register_all_brains_from_directory(
    directory: Path = Path("knowledge/brains"),
    *,
    project_root: Optional[Path] = None,
    manager: Optional[BrainManager] = None,
    skip: Optional[Iterable[str]] = None,
    overwrite: bool = False,
) -> List[MarkdownDrivenBrain]:
    """
    Walk the catalogue and register every entry whose `.md` file exists
    under `<project_root>/<directory>`. Missing files are silently
    skipped. Returns the list of newly-installed brains.
    """
    root = Path(project_root or "/app").resolve()
    target_dir = (root / directory).resolve()
    skip_set = {s for s in (skip or [])}
    installed: List[MarkdownDrivenBrain] = []
    for entry in KNOWN_BRAINS:
        if entry.spec_filename in skip_set or entry.brain_id in skip_set:
            continue
        spec_path = target_dir / entry.spec_filename
        if not spec_path.is_file():
            continue
        brain = register_brain_from_markdown(
            entry.spec_filename,
            manager=manager,
            project_root=root,
            overwrite=overwrite,
        )
        installed.append(brain)
    return installed


def unregister_brain(brain_id: str, *, manager: Optional[BrainManager] = None) -> bool:
    """Remove a markdown-driven brain from the framework."""
    mgr = manager or get_manager()
    if not mgr.registry.has(brain_id):
        return False
    mgr.unload(brain_id)
    with _lock:
        _registered.pop(brain_id, None)
    return True


# ── internals ─────────────────────────────────────────────────────────────
def _synthesise_config(spec_filename: str) -> BrainConfig:
    """Build a minimal BrainConfig for an unknown spec filename."""
    if not spec_filename.endswith(".md"):
        raise RegistrationError(f"spec filename must end with .md: {spec_filename}")
    stem = spec_filename[:-3]
    brain_id = stem.replace("-", "_")
    return BrainConfig(
        brain_id=brain_id,
        name=stem.replace("-", " ").title(),
        spec_filename=spec_filename,
        specialty="markdown-driven brain",
    )


def _config_with_root(config: BrainConfig, project_root: Path) -> BrainConfig:
    from dataclasses import replace
    return replace(config, project_root=project_root)
