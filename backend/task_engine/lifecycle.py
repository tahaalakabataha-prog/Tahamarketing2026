"""
Task Lifecycle rules.

Defines the legal transitions between TaskStatus values. Anywhere in the
engine that mutates status flows through `TaskLifecycle.assert_transition`
so illegal jumps (e.g. `completed → executing`) fail loudly.
"""
from __future__ import annotations

from typing import Dict, Set

from .contracts import TaskStatus

_ALLOWED: Dict[TaskStatus, Set[TaskStatus]] = {
    TaskStatus.CREATED: {TaskStatus.VALIDATED, TaskStatus.FAILED},
    TaskStatus.VALIDATED: {TaskStatus.PLANNED, TaskStatus.FAILED},
    TaskStatus.PLANNED: {TaskStatus.EXECUTING, TaskStatus.FAILED},
    TaskStatus.EXECUTING: {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.NEEDS_REVIEW},
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: set(),
    TaskStatus.NEEDS_REVIEW: set(),
}

_TERMINAL: Set[TaskStatus] = {TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.NEEDS_REVIEW}


class TaskLifecycle:
    """Pure utility — no state of its own."""

    @staticmethod
    def can_transition(current: TaskStatus, target: TaskStatus) -> bool:
        return target in _ALLOWED.get(current, set())

    @staticmethod
    def assert_transition(current: TaskStatus, target: TaskStatus) -> None:
        if not TaskLifecycle.can_transition(current, target):
            raise ValueError(f"Illegal Task lifecycle transition: {current.value} → {target.value}")

    @staticmethod
    def is_terminal(status: TaskStatus) -> bool:
        return status in _TERMINAL

    @staticmethod
    def allowed_next(current: TaskStatus) -> Set[TaskStatus]:
        return set(_ALLOWED.get(current, set()))
