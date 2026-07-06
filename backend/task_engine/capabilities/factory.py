"""
Capability Factory + Dependency Injection.

The factory turns declarative specifications (dicts, or a metadata + class
pair) into concrete `BaseCapability` instances, and can inject shared
dependencies (config, HTTP clients, secrets bag, …) without any capability
having to know how those dependencies are constructed.

Provider-agnostic: the factory does not know what "OpenAI" or "Gemini"
means. It only knows how to instantiate a class that satisfies the
`BaseCapability` contract.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, Optional, Type

from .base import BaseCapability
from .contracts import CapabilityKind, CapabilityMetadata
from .registry import CapabilityRegistry


# A dependency provider is any zero-arg callable that returns a value.
DependencyProvider = Callable[[], Any]
# A builder turns (metadata, resolved_deps) into a concrete capability.
CapabilityBuilder = Callable[[CapabilityMetadata, Dict[str, Any]], BaseCapability]


class CapabilityFactory:
    """
    Small IoC container specialised for capabilities.

    Usage:
        factory = CapabilityFactory()
        factory.provide("http_client", lambda: MyHttpClient())
        factory.register_class(MyLLMClass, metadata=..., dependencies=["http_client"])
        cap = factory.build(MyLLMClass.__name__)
    """

    def __init__(self) -> None:
        self._providers: Dict[str, DependencyProvider] = {}
        self._blueprints: Dict[str, Dict[str, Any]] = {}

    # ── DI ──
    def provide(self, name: str, provider: DependencyProvider) -> None:
        self._providers[name] = provider

    def has_provider(self, name: str) -> bool:
        return name in self._providers

    def resolve(self, name: str) -> Any:
        if name not in self._providers:
            raise KeyError(f"No provider registered for dependency '{name}'.")
        return self._providers[name]()

    def resolve_many(self, names: Iterable[str]) -> Dict[str, Any]:
        return {name: self.resolve(name) for name in names}

    # ── Blueprints ──
    def register_class(
        self,
        capability_cls: Type[BaseCapability],
        *,
        metadata: CapabilityMetadata,
        dependencies: Optional[Iterable[str]] = None,
        alias: Optional[str] = None,
    ) -> str:
        """
        Register a capability blueprint. `dependencies` is a list of names
        that will be resolved from the DI container and passed as **kwargs
        to the class constructor.
        """
        key = alias or capability_cls.__name__
        self._blueprints[key] = {
            "cls": capability_cls,
            "metadata": metadata,
            "dependencies": list(dependencies or []),
        }
        return key

    def register_builder(
        self,
        key: str,
        builder: CapabilityBuilder,
        *,
        metadata: CapabilityMetadata,
        dependencies: Optional[Iterable[str]] = None,
    ) -> str:
        self._blueprints[key] = {
            "builder": builder,
            "metadata": metadata,
            "dependencies": list(dependencies or []),
        }
        return key

    def blueprints(self) -> Dict[str, CapabilityMetadata]:
        return {key: bp["metadata"] for key, bp in self._blueprints.items()}

    # ── Build ──
    def build(self, key: str) -> BaseCapability:
        if key not in self._blueprints:
            raise KeyError(f"No blueprint registered under '{key}'.")
        bp = self._blueprints[key]
        metadata: CapabilityMetadata = bp["metadata"]
        deps = self.resolve_many(bp["dependencies"])
        if "builder" in bp:
            instance = bp["builder"](metadata, deps)
        else:
            cls: Type[BaseCapability] = bp["cls"]
            instance = cls(metadata=metadata, **deps)  # type: ignore[call-arg]
        if not isinstance(instance, BaseCapability):
            raise TypeError(f"Blueprint '{key}' produced a non-BaseCapability instance.")
        return instance

    def build_all(self) -> Dict[str, BaseCapability]:
        return {key: self.build(key) for key in self._blueprints}

    def build_into(self, registry: CapabilityRegistry) -> CapabilityRegistry:
        for capability in self.build_all().values():
            registry.replace(capability)
        return registry

    # ── introspection ──
    def kinds(self) -> Dict[CapabilityKind, int]:
        counts: Dict[CapabilityKind, int] = {}
        for bp in self._blueprints.values():
            kind = bp["metadata"].kind
            counts[kind] = counts.get(kind, 0) + 1
        return counts
