"""
Brain Framework — Discovery + Loader.

Discovery scans `backends/brains/*` for anything that:
  · is a python package with a `__init__.py`, OR a single `brain.py` module
  · exports a callable named `build_brain()` returning a `BaseBrain`
    instance, or a subclass of `BaseBrain` named `Brain` at module level.

Loader takes the discovered specs and imports the module, calls the
factory, and returns the brain instance. Nothing else in the framework
knows how discovery works — this keeps "add a brain by dropping a
folder" as a real capability.
"""
from __future__ import annotations

import importlib
import importlib.util
import inspect
import os
import sys
import threading
from dataclasses import dataclass
from typing import Callable, List, Optional

from .base import BaseBrain
from .config import get_settings


@dataclass(frozen=True)
class DiscoveredBrain:
    """A brain that discovery has located but not yet loaded."""
    brain_id: str            # inferred from folder name / factory metadata
    module_path: str         # dotted module path
    source_path: str         # filesystem path
    origin: str = "folder"   # "folder" | "module" | "manual"


class BrainDiscoveryError(RuntimeError):
    pass


class BrainLoaderError(RuntimeError):
    pass


# ─── Discovery ─────────────────────────────────────────────────────────────
class BrainDiscovery:
    """Scans `BRAINS_ROOT` for brain packages/modules."""

    def __init__(self, root: Optional[str] = None) -> None:
        settings = get_settings()
        self._root = root or settings.brains_root
        self._include = set(settings.discovery_include)
        self._exclude = set(settings.discovery_exclude)

    @property
    def root(self) -> str:
        return self._root

    def discover(self) -> List[DiscoveredBrain]:
        if not self._root or not os.path.isdir(self._root):
            return []
        results: List[DiscoveredBrain] = []
        for entry in sorted(os.listdir(self._root)):
            path = os.path.join(self._root, entry)
            if entry.startswith((".", "_")):
                continue
            if entry in self._exclude:
                continue
            if self._include and entry not in self._include:
                continue
            found = self._discover_entry(entry, path)
            if found is not None:
                results.append(found)
        return results

    def _discover_entry(self, entry: str, path: str) -> Optional[DiscoveredBrain]:
        # 1. package with __init__.py
        init_file = os.path.join(path, "__init__.py")
        brain_file = os.path.join(path, "brain.py")
        if os.path.isdir(path) and os.path.isfile(init_file):
            return DiscoveredBrain(
                brain_id=entry,
                module_path=self._to_module_path(init_file),
                source_path=init_file,
                origin="folder",
            )
        # 2. sibling brain.py inside a plain folder
        if os.path.isdir(path) and os.path.isfile(brain_file):
            return DiscoveredBrain(
                brain_id=entry,
                module_path=self._to_module_path(brain_file),
                source_path=brain_file,
                origin="folder",
            )
        # 3. standalone module `<entry>.py`
        if os.path.isfile(path) and path.endswith(".py") and not entry.startswith("_"):
            return DiscoveredBrain(
                brain_id=entry[:-3],
                module_path=self._to_module_path(path),
                source_path=path,
                origin="module",
            )
        return None

    def _to_module_path(self, filesystem_path: str) -> str:
        """Turn `/app/backend/brains/foo/__init__.py` → `brains.foo` (when
        the file lives under a Python-import-visible root)."""
        abs_path = os.path.abspath(filesystem_path)
        # Try each entry on sys.path — pick the longest matching prefix.
        best_relative: Optional[str] = None
        for sys_entry in sys.path:
            root = os.path.abspath(sys_entry)
            if root and abs_path.startswith(root + os.sep):
                relative = abs_path[len(root) + 1:]
                if best_relative is None or len(relative) < len(best_relative):
                    best_relative = relative
        if best_relative is None:
            # Fall back to filesystem-based module load (handled by loader).
            return abs_path
        no_ext = best_relative[:-3] if best_relative.endswith(".py") else best_relative
        return no_ext.replace(os.sep, ".").rstrip(".__init__").rstrip(".")


# ─── Loader ────────────────────────────────────────────────────────────────
class BrainLoader:
    """Imports discovered modules and instantiates their `BaseBrain`."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def load(self, discovered: DiscoveredBrain) -> BaseBrain:
        with self._lock:
            module = self._import(discovered)
            brain = self._instantiate(discovered, module)
        if not isinstance(brain, BaseBrain):
            raise BrainLoaderError(
                f"brain '{discovered.brain_id}' factory returned {type(brain).__name__}, "
                f"expected BaseBrain subclass"
            )
        return brain

    def _import(self, discovered: DiscoveredBrain):
        module_path = discovered.module_path
        try:
            # Prefer normal import
            if module_path and "/" not in module_path and "\\" not in module_path:
                return importlib.import_module(module_path)
        except Exception:  # noqa: BLE001
            pass
        # Fallback — load from filesystem path directly
        spec = importlib.util.spec_from_file_location(
            f"brain_dynamic_{discovered.brain_id}", discovered.source_path,
        )
        if spec is None or spec.loader is None:
            raise BrainLoaderError(f"cannot build import spec for {discovered.source_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def _instantiate(self, discovered: DiscoveredBrain, module) -> BaseBrain:
        # 1. explicit factory function
        factory: Optional[Callable[..., BaseBrain]] = getattr(module, "build_brain", None)
        if callable(factory):
            return factory()
        # 2. class named `Brain`
        klass = getattr(module, "Brain", None)
        if inspect.isclass(klass) and issubclass(klass, BaseBrain):
            return klass()
        # 3. first BaseBrain subclass defined at module level
        for _name, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BaseBrain) and obj is not BaseBrain:
                if obj.__module__ == module.__name__:
                    return obj()
        raise BrainLoaderError(
            f"brain '{discovered.brain_id}' exposes no build_brain() "
            f"factory, no Brain class, and no BaseBrain subclass"
        )
