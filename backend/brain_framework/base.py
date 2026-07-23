"""
Brain Framework — BaseBrain + Framework NullBrain.

`BaseBrain` is the class every future domain brain will subclass. It
extends `executive.Brain` (so it plugs directly into Executive's registry
+ selector) with framework-side conveniences:

  · a `spec: BrainSpec` (version, priority, dependencies, budget)
  · access to shared `ToolManager`, `PromptManager`, `KnowledgeLayer`,
    `SharedMemory`, `BrainContextManager`, `CommunicationBus`
  · lifecycle hooks: `on_load()`, `on_pause()`, `on_unload()`
  · structured error handling that produces a valid `BrainResponse`
    even when `run()` raises

Sub-classes implement `run(BrainRequest) → BrainResponse`. They must NOT
override `execute()` — the framework wraps `run()` with timing, error
handling, metrics, bus events and shared-memory checkpointing.

`FrameworkNullBrain` (id="framework_null_brain") is registered on boot
so the framework has at least one executable brain even before any real
brain is loaded from disk.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from executive import Brain, BrainCapability, BrainMetadata, BrainRequest, BrainResponse

from .contracts import BrainPriorityTier, BrainSpec


class BrainInitializationError(RuntimeError):
    pass


class BaseBrain(Brain):
    """
    Extended base class every framework brain subclasses. Instances are
    created by the loader with kwargs; sub-classes should keep __init__
    parameter-free (or accept only optional injected dependencies).
    """

    def __init__(
        self,
        metadata: BrainMetadata,
        *,
        spec: Optional[BrainSpec] = None,
    ) -> None:
        super().__init__(metadata)
        self._spec = spec or BrainSpec(id=metadata.id, metadata=metadata)
        # Injected by BrainManager on load — never touch until on_load().
        self.tools = None
        self.prompts = None
        self.knowledge = None
        self.shared_memory = None
        self.context_manager = None
        self.bus = None
        self._loaded = False

    # ── framework-provided accessors ──
    @property
    def spec(self) -> BrainSpec:
        return self._spec

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    # ── lifecycle hooks (safe defaults) ──
    def on_load(self) -> None:
        """Called after dependencies are injected. Override for setup."""
        return None

    def on_pause(self) -> None:
        return None

    def on_resume(self) -> None:
        return None

    def on_unload(self) -> None:
        return None

    # ── framework wiring (called by manager) ──
    def _wire(
        self,
        *,
        tools=None, prompts=None, knowledge=None,
        shared_memory=None, context_manager=None, bus=None,
    ) -> None:
        self.tools = tools
        self.prompts = prompts
        self.knowledge = knowledge
        self.shared_memory = shared_memory
        self.context_manager = context_manager
        self.bus = bus

    def _mark_loaded(self) -> None:
        self._loaded = True

    # ── canonical execute() — sub-classes implement run() instead ──
    def execute(self, request: BrainRequest) -> BrainResponse:
        start = time.perf_counter()
        try:
            response = self.run(request)
        except Exception as error:  # noqa: BLE001 — surface as failed response
            latency = round((time.perf_counter() - start) * 1000.0, 2)
            return BrainResponse(
                brain_id=self.id,
                step_id=request.step_id,
                status="failed",
                output={},
                confidence=0.0,
                errors=[str(error)],
                reasoning=[f"{type(error).__name__}: {error}"],
                metadata={"latency_ms": latency},
            )
        latency = round((time.perf_counter() - start) * 1000.0, 2)
        # Ensure caller filled in required fields; be defensive.
        if not response.brain_id:
            response = response.model_copy(update={"brain_id": self.id})
        if response.step_id is None:
            response = response.model_copy(update={"step_id": request.step_id})
        meta = dict(response.metadata)
        meta.setdefault("latency_ms", latency)
        response = response.model_copy(update={"metadata": meta})
        return response

    # ── subclasses must override this ──
    def run(self, request: BrainRequest) -> BrainResponse:  # pragma: no cover — abstract
        raise NotImplementedError("BaseBrain subclasses must implement run()")

    # ── helpful defaults ──
    def resolve_capabilities(self) -> List[str]:
        return [cap.id for cap in self.metadata.capabilities]


class FrameworkNullBrain(BaseBrain):
    """Framework's own null brain — distinct from Executive's minimal one.
    Kept intentionally rich (declares the framework's `default` capability)
    so the framework is exercisable even before domain brains land."""

    ID = "framework_null_brain"

    def __init__(self) -> None:
        metadata = BrainMetadata(
            id=self.ID,
            name="Framework Null Brain",
            specialty="framework fallback",
            description="Framework-provided fallback brain for uncovered capabilities.",
            capabilities=[BrainCapability(id="default", name="Default")],
            supported_actions=["analyze", "generate", "review", "plan", "any"],
            keywords=["fallback", "framework", "null"],
            confidence_baseline=0.5,
            tags=["builtin", "framework"],
        )
        super().__init__(metadata, spec=BrainSpec(
            id=self.ID, metadata=metadata, version="1.0.0",
            priority=BrainPriorityTier.P3, tags=["builtin"], autoload=True,
        ))

    def on_load(self) -> None:
        # Nothing to prepare; kept for symmetry.
        return None

    def run(self, request: BrainRequest) -> BrainResponse:
        objective = request.inputs.get("objective") or request.inputs.get("prompt") or ""
        return BrainResponse(
            brain_id=self.id,
            step_id=request.step_id,
            status="completed",
            output={
                "handled_by": self.id,
                "action": request.action,
                "objective_preview": str(objective)[:512],
            },
            confidence=self.metadata.confidence_baseline,
            reasoning=[f"framework_null_brain fallback for action='{request.action}'"],
        )
