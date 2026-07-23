"""
Brain Framework — BrainManager (facade).

The single entry point the rest of the platform uses. Wires every
subsystem together and exposes a small, focused public surface:

  · register / register_class
  · discover_and_load (folder-based)
  · execute (single brain, direct)
  · submit / drain (queued)
  · collaborate (fan-out)
  · get_status / list_status / diagnostics
  · pause / resume / unload
"""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Type

from executive import BrainResponse

from .base import BaseBrain, FrameworkNullBrain
from .communication import CollaborationEngine, CommunicationBus, ConflictResolver
from .config import get_settings
from .context import BrainContextManager, BrainKnowledgeLayer, BrainSharedMemory
from .contracts import (
    BrainHealth,
    BrainPriorityTier,
    BrainSpec,
    BrainState,
    BrainStatus,
    CollaborationRequest,
    CollaborationResult,
    QueuedTask,
)
from .discovery import BrainDiscovery, BrainLoader, DiscoveredBrain
from .lifecycle import BrainLifecycleManager, CapabilityEngine
from .observability import BrainDiagnostics, BrainMetrics, BrainMonitoring
from .registry import BrainRegistry, default_registry
from .runtime import BrainLogger, BrainRuntime
from .scheduling import ExecutionQueue, PrioritySystem, Scheduler
from .tooling import BrainPromptManager, BrainToolManager


class BrainManager:
    def __init__(
        self, *,
        registry: Optional[BrainRegistry] = None,
        project_root: Optional[str] = "/app",
    ) -> None:
        self._registry = registry or default_registry()
        self._bus = CommunicationBus()
        self._lifecycle = BrainLifecycleManager(bus=self._bus)
        self._metrics = BrainMetrics()
        self._logger = BrainLogger()
        self._runtime = BrainRuntime(
            lifecycle=self._lifecycle, metrics=self._metrics,
            bus=self._bus, logger=self._logger,
        )
        self._priority = PrioritySystem()
        self._queue = ExecutionQueue()
        self._scheduler = Scheduler(
            queue=self._queue, registry=self._registry,
            runtime=self._runtime, priority=self._priority,
        )
        self._shared_memory = BrainSharedMemory()
        self._context_manager = BrainContextManager(shared_memory=self._shared_memory)
        self._knowledge = BrainKnowledgeLayer(project_root=project_root)
        self._tools = BrainToolManager()
        self._prompts = BrainPromptManager()
        self._capability_engine = CapabilityEngine(
            registry=self._registry, lifecycle=self._lifecycle, metrics=self._metrics,
        )
        self._collaboration = CollaborationEngine(
            registry=self._registry, runtime=self._runtime,
            bus=self._bus, resolver=ConflictResolver(),
        )
        self._discovery = BrainDiscovery()
        self._loader = BrainLoader()
        self._monitoring = BrainMonitoring(self._metrics, self._lifecycle)
        self._diagnostics = BrainDiagnostics(
            registry=self._registry, lifecycle=self._lifecycle,
            metrics=self._metrics, monitoring=self._monitoring,
            queue=self._queue, bus=self._bus, tools=self._tools,
            prompts=self._prompts, shared_memory=self._shared_memory,
        )
        self._lock = threading.Lock()

        # Seed with framework null brain so the platform is exercisable
        # end-to-end before any real brain lands.
        self._seed_null_brain()

        # Optional autodiscover
        if get_settings().auto_discover_on_boot:
            try:
                self.discover_and_load()
            except Exception:  # noqa: BLE001 — never block boot on discovery
                pass

    def _seed_null_brain(self) -> None:
        if self._registry.has(FrameworkNullBrain.ID):
            # Registry survives resets; make sure lifecycle knows about this brain.
            if self._lifecycle.state_of(FrameworkNullBrain.ID) is BrainState.REGISTERED and (
                self._lifecycle.last_change_at(FrameworkNullBrain.ID) is None
            ):
                # Never registered with THIS lifecycle instance; treat as fresh.
                self._lifecycle.register(FrameworkNullBrain.ID)
                self._lifecycle.transition(FrameworkNullBrain.ID, BrainState.LOADING)
                self._lifecycle.transition(FrameworkNullBrain.ID, BrainState.READY)
            return
        brain = FrameworkNullBrain()
        self._install(brain, folder="__framework__")

    # ── introspection ──
    @property
    def registry(self) -> BrainRegistry:
        return self._registry

    @property
    def bus(self) -> CommunicationBus:
        return self._bus

    @property
    def lifecycle(self) -> BrainLifecycleManager:
        return self._lifecycle

    @property
    def metrics(self) -> BrainMetrics:
        return self._metrics

    @property
    def logger(self) -> BrainLogger:
        return self._logger

    @property
    def queue(self) -> ExecutionQueue:
        return self._queue

    @property
    def scheduler(self) -> Scheduler:
        return self._scheduler

    @property
    def priority(self) -> PrioritySystem:
        return self._priority

    @property
    def shared_memory(self) -> BrainSharedMemory:
        return self._shared_memory

    @property
    def context_manager(self) -> BrainContextManager:
        return self._context_manager

    @property
    def knowledge(self) -> BrainKnowledgeLayer:
        return self._knowledge

    @property
    def tools(self) -> BrainToolManager:
        return self._tools

    @property
    def prompts(self) -> BrainPromptManager:
        return self._prompts

    @property
    def capability_engine(self) -> CapabilityEngine:
        return self._capability_engine

    @property
    def collaboration(self) -> CollaborationEngine:
        return self._collaboration

    @property
    def runtime(self) -> BrainRuntime:
        return self._runtime

    # ── registration ──
    def register(self, brain: BaseBrain, *, overwrite: bool = False, folder: Optional[str] = None) -> BaseBrain:
        return self._install(brain, folder=folder, overwrite=overwrite)

    def register_class(self, brain_class: Type[BaseBrain], *, overwrite: bool = False) -> BaseBrain:
        return self._install(brain_class(), overwrite=overwrite)

    def _install(self, brain: BaseBrain, *, folder: Optional[str] = None, overwrite: bool = False) -> BaseBrain:
        spec = brain.spec
        if folder and not spec.folder:
            brain._spec = spec.model_copy(update={"folder": folder})  # noqa: SLF001
        # inject dependencies
        brain._wire(  # noqa: SLF001
            tools=self._tools, prompts=self._prompts, knowledge=self._knowledge,
            shared_memory=self._shared_memory, context_manager=self._context_manager,
            bus=self._bus,
        )
        # register + lifecycle
        self._registry.register(brain, overwrite=overwrite)
        self._lifecycle.register(brain.id)
        try:
            self._lifecycle.transition(brain.id, BrainState.LOADING, note="loading")
            brain.on_load()
            brain._mark_loaded()  # noqa: SLF001
            self._lifecycle.transition(brain.id, BrainState.READY, note="ready")
        except Exception as error:  # noqa: BLE001
            self._lifecycle.transition(brain.id, BrainState.ERRORED, note=f"on_load failed: {error}")
        self._bus.publish("brain.registered", payload={"brain_id": brain.id}, sender="framework")
        return brain

    # ── discovery ──
    def discover(self) -> List[DiscoveredBrain]:
        return self._discovery.discover()

    def discover_and_load(self) -> List[BaseBrain]:
        loaded: List[BaseBrain] = []
        for discovered in self._discovery.discover():
            if self._registry.has(discovered.brain_id):
                continue
            try:
                brain = self._loader.load(discovered)
                self._install(brain, folder=discovered.source_path)
                loaded.append(brain)
            except Exception as error:  # noqa: BLE001
                self._logger.log(
                    brain_id=discovered.brain_id, level="error",
                    message=f"discovery load failed: {error}",
                    details={"source": discovered.source_path},
                )
        return loaded

    # ── lifecycle control ──
    def pause(self, brain_id: str, *, note: Optional[str] = None) -> BrainState:
        brain = self._registry.get(brain_id)
        if brain is not None:
            try:
                brain.on_pause()
            except Exception:  # noqa: BLE001
                pass
        return self._lifecycle.transition(brain_id, BrainState.PAUSED, note=note or "paused via manager")

    def resume(self, brain_id: str) -> BrainState:
        brain = self._registry.get(brain_id)
        state = self._lifecycle.transition(brain_id, BrainState.READY, note="resumed")
        if brain is not None:
            try:
                brain.on_resume()
            except Exception:  # noqa: BLE001
                pass
        return state

    def unload(self, brain_id: str) -> None:
        brain = self._registry.get(brain_id)
        if brain is not None:
            try:
                brain.on_unload()
            except Exception:  # noqa: BLE001
                pass
        self._lifecycle.transition(brain_id, BrainState.UNLOADED, note="unloaded")
        self._registry.unregister(brain_id)

    # ── execution ──
    def execute(
        self, brain_id: str, *, action: str,
        inputs: Optional[Dict[str, Any]] = None,
        context: Optional[Dict[str, Any]] = None,
        step_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> BrainResponse:
        brain = self._registry.get(brain_id)
        if brain is None:
            return BrainResponse(
                brain_id=brain_id, step_id=step_id, status="failed",
                output={}, confidence=0.0, errors=[f"brain '{brain_id}' not registered"],
            )
        return self._runtime.run(
            brain, action=action, inputs=inputs or {}, context=context or {},
            step_id=step_id, correlation_id=correlation_id,
        )

    def submit(self, brain_id: str, *, action: str,
               inputs: Optional[Dict[str, Any]] = None,
               context: Optional[Dict[str, Any]] = None,
               priority: Optional[BrainPriorityTier] = None) -> QueuedTask:
        brain = self._registry.get(brain_id)
        tier = priority or (brain.spec.priority if brain else BrainPriorityTier.P1)
        task = QueuedTask(
            brain_id=brain_id, action=action,
            inputs=inputs or {}, context=context or {},
            priority=tier,
        )
        return self._scheduler.submit(task)

    def collaborate(self, request: CollaborationRequest) -> CollaborationResult:
        return self._collaboration.collaborate(request)

    # ── status & diagnostics ──
    def get_status(self, brain_id: str) -> Optional[BrainStatus]:
        spec = self._registry.spec_of(brain_id)
        if spec is None:
            return None
        stats = self._metrics.stats_of(brain_id) or BrainStats_new(brain_id)
        return BrainStatus(
            brain_id=brain_id,
            state=self._lifecycle.state_of(brain_id),
            health=self._lifecycle.health_of(brain_id),
            priority=spec.priority,
            version=spec.version,
            stats=stats,
            notes=self._lifecycle.notes_of(brain_id),
            last_state_change_at=self._lifecycle.last_change_at(brain_id) or spec.registered_at,
        )

    def list_status(self) -> List[BrainStatus]:
        return [self.get_status(bid) for bid in self._registry.list_ids() if self.get_status(bid)]

    def diagnostics(self) -> Dict[str, Any]:
        return self._diagnostics.snapshot()


def BrainStats_new(brain_id: str):
    from .contracts import BrainStats
    return BrainStats(brain_id=brain_id)


# ─── module-level singleton ────────────────────────────────────────────────
_manager_lock = threading.Lock()
_manager_singleton: Optional[BrainManager] = None


def get_manager() -> BrainManager:
    global _manager_singleton
    if _manager_singleton is None:
        with _manager_lock:
            if _manager_singleton is None:
                _manager_singleton = BrainManager()
    return _manager_singleton


def reset_manager() -> None:
    """For tests only."""
    global _manager_singleton
    with _manager_lock:
        _manager_singleton = None
