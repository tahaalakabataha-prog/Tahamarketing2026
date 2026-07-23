"""
Brain Framework — Priority System + Execution Queue + Scheduler.

`PrioritySystem`  → integer weight for a `BrainPriorityTier` + explicit
                    overrides per brain id.
`ExecutionQueue`  → thread-safe priority-ordered queue of `QueuedTask`s.
`Scheduler`       → synchronous scheduler that pops tasks and dispatches
                    them to `BrainRuntime`. Runs on-demand (single tick)
                    or as a bounded loop.
"""
from __future__ import annotations

import heapq
import itertools
import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .config import get_settings
from .contracts import BrainPriorityTier, QueuedTask


# ─── PrioritySystem ───────────────────────────────────────────────────────
_TIER_WEIGHTS = {
    BrainPriorityTier.P0: 0,
    BrainPriorityTier.P1: 1,
    BrainPriorityTier.P2: 2,
    BrainPriorityTier.P3: 3,
}


class PrioritySystem:
    def __init__(self) -> None:
        self._overrides: Dict[str, int] = {}
        self._lock = threading.Lock()

    def weight_for(self, brain_id: str, tier: BrainPriorityTier) -> int:
        with self._lock:
            if brain_id in self._overrides:
                return self._overrides[brain_id]
        return _TIER_WEIGHTS.get(tier, 1)

    def override(self, brain_id: str, weight: int) -> None:
        with self._lock:
            self._overrides[brain_id] = int(weight)

    def clear_override(self, brain_id: str) -> None:
        with self._lock:
            self._overrides.pop(brain_id, None)

    def clear(self) -> None:
        with self._lock:
            self._overrides.clear()

    def snapshot(self) -> Dict[str, int]:
        with self._lock:
            return dict(self._overrides)


# ─── ExecutionQueue ───────────────────────────────────────────────────────
class ExecutionQueueError(Exception):
    pass


class ExecutionQueue:
    def __init__(self, *, max_size: Optional[int] = None) -> None:
        cap = max_size if max_size is not None else get_settings().queue_max_size
        self._max_size = max(1, int(cap))
        self._heap: List[tuple] = []      # (weight, sequence, task)
        self._by_id: Dict[str, QueuedTask] = {}
        self._sequence = itertools.count()
        self._lock = threading.Lock()

    def enqueue(self, task: QueuedTask, weight: int) -> QueuedTask:
        with self._lock:
            if len(self._heap) >= self._max_size:
                raise ExecutionQueueError("queue is full")
            seq = next(self._sequence)
            heapq.heappush(self._heap, (weight, seq, task))
            self._by_id[task.task_id] = task
        return task

    def dequeue(self) -> Optional[QueuedTask]:
        with self._lock:
            while self._heap:
                _weight, _seq, task = heapq.heappop(self._heap)
                if task.status == "queued":
                    task.status = "running"
                    task.started_at = datetime.now(timezone.utc)
                    return task
            return None

    def peek(self) -> Optional[QueuedTask]:
        with self._lock:
            return self._heap[0][2] if self._heap else None

    def get(self, task_id: str) -> Optional[QueuedTask]:
        with self._lock:
            return self._by_id.get(task_id)

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            task = self._by_id.get(task_id)
            if task is None or task.status != "queued":
                return False
            task.status = "failed"
            task.error = "cancelled"
            task.completed_at = datetime.now(timezone.utc)
            return True

    def size(self) -> int:
        with self._lock:
            return sum(1 for _w, _s, t in self._heap if t.status == "queued")

    def snapshot(self, *, limit: int = 50) -> List[QueuedTask]:
        with self._lock:
            items = [task for _w, _s, task in sorted(self._heap)]
        return items[:limit]

    def clear(self) -> None:
        with self._lock:
            self._heap.clear()
            self._by_id.clear()


# ─── Scheduler ────────────────────────────────────────────────────────────
class Scheduler:
    """
    Synchronous scheduler that drains the queue via `runtime.run(...)`.
    Callers invoke `tick()` for a single dispatch (used by tests and API
    endpoints) or `drain(max_tasks=N)` to run to completion / budget.
    """

    def __init__(
        self, *,
        queue: ExecutionQueue,
        registry,                             # BrainRegistry
        runtime,                              # BrainRuntime
        priority: PrioritySystem,
    ) -> None:
        self._queue = queue
        self._registry = registry
        self._runtime = runtime
        self._priority = priority
        self._lock = threading.Lock()
        self._executing = 0

    @property
    def executing(self) -> int:
        return self._executing

    def submit(self, task: QueuedTask) -> QueuedTask:
        brain = self._registry.get(task.brain_id)
        priority_tier = brain.spec.priority if brain else BrainPriorityTier.P1
        weight = self._priority.weight_for(task.brain_id, priority_tier)
        return self._queue.enqueue(task, weight)

    def tick(self) -> Optional[QueuedTask]:
        task = self._queue.dequeue()
        if task is None:
            return None
        brain = self._registry.get(task.brain_id)
        if brain is None:
            task.status = "failed"
            task.error = f"brain '{task.brain_id}' not registered"
            task.completed_at = datetime.now(timezone.utc)
            return task
        with self._lock:
            self._executing += 1
        try:
            response = self._runtime.run(
                brain, action=task.action, inputs=task.inputs, context=task.context,
            )
            task.result = response.model_dump()
            task.status = "completed" if response.status == "completed" else "failed"
            task.error = None if response.status == "completed" else "; ".join(response.errors or [])
        except Exception as error:  # noqa: BLE001
            task.status = "failed"
            task.error = str(error)
        finally:
            task.completed_at = datetime.now(timezone.utc)
            with self._lock:
                self._executing -= 1
        return task

    def drain(self, *, max_tasks: int = 100, max_seconds: float = 30.0) -> List[QueuedTask]:
        settings = get_settings()
        max_concurrent = max(1, settings.max_concurrent_executions)
        drained: List[QueuedTask] = []
        started = time.perf_counter()
        while len(drained) < max_tasks:
            if self._executing >= max_concurrent:
                # In this synchronous scheduler we never actually block, but
                # respect the cap for symmetry with async schedulers.
                break
            task = self.tick()
            if task is None:
                break
            drained.append(task)
            if (time.perf_counter() - started) > max_seconds:
                break
        return drained
