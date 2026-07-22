"""
Executive Intelligence — Planning subsystems.

Six coordinated planners collaborate to turn analysis into a concrete
ExecutionPlan:

  · StrategySelector  — picks StrategyId from task + risk profile.
  · BrainSelector     — resolves capability names → concrete brains.
  · PriorityManager   — assigns Priority to each step.
  · WorkflowBuilder   — orders steps + inserts dependencies.
  · ExecutionPlanner  — merges brain choices + workflow into steps.
  · PlanningEngine    — the public entry-point orchestrating the five.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .brain_interfaces import Brain, BrainRegistry
from .contracts import (
    AnalyzedGoal,
    AnalyzedTask,
    ExecutionPlan,
    ExecutionStep,
    ExecutiveRequest,
    Priority,
    RiskAssessment,
    RiskLevel,
    StrategyId,
    TaskCategory,
)


# ─── Strategy Selector ─────────────────────────────────────────────────────
class StrategySelector:
    def select(
        self, task: AnalyzedTask, goal: AnalyzedGoal, risk: RiskAssessment,
        request: ExecutiveRequest, *, default: StrategyId = StrategyId.STANDARD,
    ) -> StrategyId:
        # explicit override via request metadata wins
        forced = request.metadata.get("strategy")
        if isinstance(forced, str):
            try:
                return StrategyId(forced)
            except ValueError:
                pass

        # high risk → conservative
        if risk.overall in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            return StrategyId.CONSERVATIVE

        # research-heavy tasks
        if task.category in (TaskCategory.RESEARCH, TaskCategory.ANALYSIS) and task.complexity_score > 0.5:
            return StrategyId.DEEP_RESEARCH

        # creative work benefits from creative-first
        if task.category is TaskCategory.CREATIVE:
            return StrategyId.CREATIVE_FIRST

        # short/simple → fast track
        if task.complexity_score < 0.25 and len(task.required_capabilities) == 1:
            return StrategyId.FAST_TRACK

        return default


# ─── Brain Selector ────────────────────────────────────────────────────────
class BrainSelector:
    """
    Resolves each required capability into a concrete `Brain` from the
    registry. Falls back to `null_brain` when nothing matches — never
    raises. Returns a list of `(capability_id, brain)` pairs in the same
    order as `task.required_capabilities`.
    """

    def __init__(self, registry: BrainRegistry) -> None:
        self._registry = registry

    def _pick_for_capability(self, capability_id: str) -> Brain:
        # 1. direct id match
        direct = self._registry.get(capability_id)
        if direct is not None:
            return direct
        # 2. by declared capability
        candidates = self._registry.find_by_capability(capability_id)
        if candidates:
            return candidates[0]
        # 3. by keyword
        keyword_candidates = self._registry.find_by_keyword(capability_id)
        if keyword_candidates:
            return keyword_candidates[0]
        # 4. fallback
        return self._registry.get("null_brain")  # always present

    def select(self, task: AnalyzedTask) -> List[tuple[str, Brain]]:
        selections: List[tuple[str, Brain]] = []
        seen_brain_ids: set[str] = set()
        for capability in task.required_capabilities or ["null_brain"]:
            brain = self._pick_for_capability(capability)
            if brain is None:
                continue
            key = (capability, brain)
            # avoid duplicating the same brain for the same capability slot
            if brain.id in seen_brain_ids and len(task.required_capabilities) > 1:
                continue
            seen_brain_ids.add(brain.id)
            selections.append((capability, brain))
        if not selections:
            selections.append(("fallback", self._registry.get("null_brain")))
        return selections


# ─── Priority Manager ──────────────────────────────────────────────────────
class PriorityManager:
    def assign(
        self,
        request: ExecutiveRequest,
        step_index: int,
        total_steps: int,
        strategy: StrategyId,
    ) -> Priority:
        # explicit request hint wins
        if request.priority_hint is not None:
            return request.priority_hint
        # first step is always at least P1
        if step_index == 0:
            return Priority.P0 if strategy is StrategyId.FAST_TRACK else Priority.P1
        # last step (delivery / synthesis) → P1
        if step_index == total_steps - 1:
            return Priority.P1
        # conservative strategy stretches priorities down
        if strategy is StrategyId.CONSERVATIVE:
            return Priority.P2
        return Priority.P1


# ─── Workflow Builder ─────────────────────────────────────────────────────
class WorkflowBuilder:
    """
    Given a list of (capability, brain) pairs and a strategy, decide the
    action per step and the dependency graph. Keeps the graph linear
    unless the strategy explicitly parallelises.
    """

    def build(
        self,
        selections: List[tuple[str, "Brain"]],
        strategy: StrategyId,
        task: AnalyzedTask,
    ) -> List[Dict[str, object]]:
        # STANDARD / CONSERVATIVE / FAST_TRACK → linear
        # DEEP_RESEARCH → extra 'validate' step at the end
        # CREATIVE_FIRST → put creative-tagged brains first
        selections = list(selections)
        if strategy is StrategyId.CREATIVE_FIRST:
            selections.sort(key=lambda pair: 0 if ("creative" in " ".join(pair[1].metadata.tags).lower()
                                                   or "creative" in pair[0].lower()) else 1)

        workflow: List[Dict[str, object]] = []
        for index, (capability, brain) in enumerate(selections):
            action = "analyze"
            if task.category is TaskCategory.CONTENT:
                action = "generate" if index >= max(0, len(selections) - 1) else "analyze"
            elif task.category is TaskCategory.CAMPAIGN:
                action = "generate" if index >= max(0, len(selections) - 1) else "analyze"
            elif task.category is TaskCategory.CREATIVE:
                action = "generate"
            elif task.category is TaskCategory.STRATEGY and index == len(selections) - 1:
                action = "synthesize"
            elif task.category is TaskCategory.ADVISORY and index == len(selections) - 1:
                action = "recommend"
            if not brain.matches_action(action) and brain.matches_action("any") is False:
                # fallback to a supported action
                supported = brain.metadata.supported_actions
                if supported:
                    action = supported[0]

            entry: Dict[str, object] = {
                "capability": capability,
                "brain": brain,
                "action": action,
                "depends_on": [index - 1] if index > 0 else [],
            }
            workflow.append(entry)

        if strategy is StrategyId.DEEP_RESEARCH and workflow:
            # append a 'validate' step reusing the last brain
            last = workflow[-1]
            workflow.append({
                "capability": last["capability"],
                "brain": last["brain"],
                "action": "review",
                "depends_on": [len(workflow) - 1],
            })

        return workflow


# ─── Execution Planner ────────────────────────────────────────────────────
class ExecutionPlanner:
    """Turns a resolved workflow into an ordered list of `ExecutionStep`s."""

    def __init__(self, priority_manager: Optional[PriorityManager] = None) -> None:
        self._priority = priority_manager or PriorityManager()

    def plan(
        self,
        request: ExecutiveRequest,
        task: AnalyzedTask,
        goal: AnalyzedGoal,
        workflow: List[Dict[str, object]],
        strategy: StrategyId,
    ) -> List[ExecutionStep]:
        steps: List[ExecutionStep] = []
        total = len(workflow)
        for index, entry in enumerate(workflow):
            brain: Brain = entry["brain"]  # type: ignore[assignment]
            priority = self._priority.assign(request, index, total, strategy)
            step_inputs = {
                "objective": task.normalized_objective,
                "primary_goal": goal.primary_goal,
                "sub_goals": goal.sub_goals,
                "entities": task.entities,
                "capability": entry["capability"],
                "context": request.context,
            }
            steps.append(ExecutionStep(
                order=index + 1,
                brain_id=brain.id,
                action=str(entry["action"]),
                inputs=step_inputs,
                depends_on=[d + 1 for d in entry.get("depends_on", [])],  # type: ignore[arg-type]
                priority=priority,
                expected_confidence=float(brain.metadata.confidence_baseline),
                reasoning=[f"capability={entry['capability']}", f"brain={brain.id}"],
            ))
        return steps


# ─── Planning Engine (facade) ─────────────────────────────────────────────
class PlanningEngine:
    def __init__(
        self,
        *,
        strategy_selector: Optional[StrategySelector] = None,
        brain_selector: Optional[BrainSelector] = None,
        workflow_builder: Optional[WorkflowBuilder] = None,
        execution_planner: Optional[ExecutionPlanner] = None,
        priority_manager: Optional[PriorityManager] = None,
        brain_registry: Optional[BrainRegistry] = None,
    ) -> None:
        if brain_selector is None:
            if brain_registry is None:
                raise ValueError("either brain_selector or brain_registry must be provided")
            brain_selector = BrainSelector(brain_registry)
        self._strategy = strategy_selector or StrategySelector()
        self._brains = brain_selector
        self._workflow = workflow_builder or WorkflowBuilder()
        self._planner = execution_planner or ExecutionPlanner(priority_manager)

    def build_plan(
        self, request: ExecutiveRequest, task: AnalyzedTask, goal: AnalyzedGoal, risk: RiskAssessment,
    ) -> ExecutionPlan:
        strategy = self._strategy.select(task, goal, risk, request)
        selections = self._brains.select(task)
        workflow = self._workflow.build(selections, strategy, task)
        steps = self._planner.plan(request, task, goal, workflow, strategy)

        # trim to max_plan_steps
        from .config import get_settings
        cap = get_settings().max_plan_steps
        if len(steps) > cap:
            steps = steps[:cap]

        estimated_confidence = round(
            sum(step.expected_confidence for step in steps) / max(1, len(steps)) * 100.0,
            2,
        )
        return ExecutionPlan(
            request_id=request.request_id,
            strategy=strategy,
            steps=steps,
            estimated_total_confidence=estimated_confidence,
            reasoning=[
                f"strategy={strategy.value}",
                f"selections={[cap for cap, _ in selections]}",
                f"steps={len(steps)}",
            ],
            metadata={"total_brains": len(selections)},
        )
