"""
Executive Intelligence — ExecutiveEngine (top-level orchestrator).

The single class the outside world touches. Wires together:

    request        →   TaskAnalyzer / GoalAnalyzer / RiskAnalyzer
                   →   PlanningEngine
                   →   DecisionEngine.should_execute()
                   →   Step execution loop (per-brain)
                   →   QualityController
                   →   RetryController (loop if quality low)
                   →   ApprovalEngine
                   →   DecisionEngine.terminal_status()
                   →   ExecutiveResult (with timeline + events + logs)

Public API:
    engine.execute(request) → ExecutiveResult
    engine.plan_only(request) → ExecutiveResult (dry-run)
    engine.get_run(run_id) → ExecutiveResult | None
    engine.diagnostics() → dict
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from .analyzers import GoalAnalyzer, RiskAnalyzer, TaskAnalyzer
from .brain_interfaces import Brain, BrainRegistry, BrainRequest, default_brain_registry
from .config import ExecutiveSettings, get_settings
from .context_assembly import ContextAssembly
from .contracts import (
    AnalyzedGoal,
    AnalyzedTask,
    ApprovalDecision,
    ApprovalStatus,
    ExecutionPlan,
    ExecutionStep,
    ExecutiveRequest,
    ExecutiveResult,
    ExecutiveStatus,
    QualityReport,
    RiskAssessment,
    StepResult,
    StepStatus,
)
from .decision import DecisionEngine
from .memory import ExecutiveMemory, ExecutiveState, SessionManager
from .observability import (
    ExecutiveDiagnostics,
    ExecutiveEvents,
    ExecutiveLogger,
    ExecutiveTimeline,
)
from .planning import PlanningEngine
from .quality import ApprovalEngine, QualityController, RetryController


class ExecutiveEngine:
    def __init__(
        self,
        *,
        brain_registry: Optional[BrainRegistry] = None,
        settings: Optional[ExecutiveSettings] = None,
        logger: Optional[ExecutiveLogger] = None,
        events: Optional[ExecutiveEvents] = None,
        session_manager: Optional[SessionManager] = None,
        memory: Optional[ExecutiveMemory] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._brains = brain_registry or default_brain_registry()
        self._task_analyzer = TaskAnalyzer()
        self._goal_analyzer = GoalAnalyzer()
        self._risk_analyzer = RiskAnalyzer()
        self._planner = PlanningEngine(brain_registry=self._brains)
        self._context = ContextAssembly()
        self._quality = QualityController(settings=self._settings)
        self._decision = DecisionEngine(self._settings)
        self._retry = RetryController(decision_engine=self._decision, settings=self._settings)
        self._approval = ApprovalEngine(decision_engine=self._decision, settings=self._settings)
        self._logger = logger or ExecutiveLogger()
        self._events = events or ExecutiveEvents()
        self._sessions = session_manager or SessionManager()
        self._memory = memory or ExecutiveMemory()
        self._diagnostics = ExecutiveDiagnostics(
            registry=self._brains, logger=self._logger, events=self._events,
            session_manager=self._sessions, memory=self._memory,
        )
        self._runs: Dict[str, ExecutiveResult] = {}   # by run_id

    # ── public accessors ──
    @property
    def brains(self) -> BrainRegistry:
        return self._brains

    @property
    def logger(self) -> ExecutiveLogger:
        return self._logger

    @property
    def events(self) -> ExecutiveEvents:
        return self._events

    @property
    def sessions(self) -> SessionManager:
        return self._sessions

    @property
    def memory(self) -> ExecutiveMemory:
        return self._memory

    def diagnostics(self) -> Dict[str, Any]:
        return self._diagnostics.snapshot()

    def get_run(self, run_id: str) -> Optional[ExecutiveResult]:
        return self._runs.get(run_id)

    def recent_runs(self, limit: int = 20) -> List[ExecutiveResult]:
        items = list(self._runs.values())
        return list(reversed(items))[: max(1, limit)]

    # ── main entrypoints ──
    def plan_only(self, request: ExecutiveRequest) -> ExecutiveResult:
        forced = request.model_copy(update={"dry_run": True})
        return self.execute(forced)

    def execute(self, request: ExecutiveRequest) -> ExecutiveResult:
        state = ExecutiveState(request.request_id)
        timeline = ExecutiveTimeline()
        result = ExecutiveResult(
            request_id=request.request_id,
            status=ExecutiveStatus.RECEIVED,
        )
        session = self._sessions.get_or_create(request.session_id)

        try:
            self._enter_phase(state, timeline, result, ExecutiveStatus.ANALYZING, "analyzing objective")
            task = self._task_analyzer.analyze(request)
            goal = self._goal_analyzer.analyze(request, task)
            risk = self._risk_analyzer.analyze(request, task)
            result.task = task
            result.goal = goal
            result.risk = risk
            self._events.publish("analysis.completed", {
                "request_id": request.request_id,
                "category": task.category.value,
                "risk": risk.overall.value,
            })

            self._enter_phase(state, timeline, result, ExecutiveStatus.PLANNING, "building execution plan")
            plan = self._planner.build_plan(request, task, goal, risk)
            result.plan = plan
            self._events.publish("plan.built", {
                "request_id": request.request_id, "steps": len(plan.steps),
                "strategy": plan.strategy.value,
            })

            if not self._decision.should_execute(plan, risk, request):
                # dry-run OR aborted plan
                result.status = ExecutiveStatus.COMPLETED if request.dry_run else ExecutiveStatus.REJECTED
                result.final_message = (
                    "خطة جاهزة بدون تنفيذ (dry-run)." if request.dry_run
                    else "تم إيقاف التنفيذ (مخاطرة عالية أو خطة فارغة)."
                )
                result.confidence = plan.estimated_total_confidence
                result.timeline = timeline.snapshot()
                self._finalize(result, session, timeline, request)
                return result

            # execution loop with retry
            attempts = 0
            quality_report: Optional[QualityReport] = None
            executed_results: List[StepResult] = []
            while attempts < self._settings.max_retry_attempts + 1:
                attempts += 1
                state.attempts = attempts
                result.attempts = attempts
                self._enter_phase(
                    state, timeline, result,
                    ExecutiveStatus.EXECUTING if attempts == 1 else ExecutiveStatus.RETRYING,
                    f"executing (attempt {attempts})",
                )
                executed_results = self._run_steps(request, task, goal, risk, plan, timeline)
                result.steps = executed_results

                self._enter_phase(state, timeline, result, ExecutiveStatus.EVALUATING, "evaluating quality")
                quality_report = self._quality.evaluate(executed_results)
                result.quality = quality_report
                self._events.publish("quality.evaluated", {
                    "request_id": request.request_id,
                    "score": quality_report.overall_score,
                    "meets_threshold": quality_report.meets_threshold,
                    "attempt": attempts,
                })
                if not self._retry.should_retry(quality_report, attempts):
                    break
                self._logger.log(
                    request_id=request.request_id, phase=ExecutiveStatus.RETRYING,
                    message=f"quality {quality_report.overall_score:.1f} < retry threshold, retrying",
                )

            assert quality_report is not None  # loop ran at least once

            # approval
            self._enter_phase(state, timeline, result, ExecutiveStatus.AWAITING_APPROVAL, "approval decision")
            approval = self._approval.approve(quality_report, risk, executed_results)
            result.approval = approval
            self._events.publish("approval.decided", {
                "request_id": request.request_id, "status": approval.status.value,
                "approver": approval.approver,
            })

            # terminal status + final message
            terminal = self._decision.terminal_status(approval, quality_report, executed_results, result.errors)
            result.status = terminal
            result.confidence = quality_report.overall_score
            result.output = self._aggregate_output(executed_results, task, goal, plan)
            result.final_message = self._decision.final_message(terminal, approval, quality_report)
            self._enter_phase(state, timeline, result, terminal, result.final_message)

        except Exception as error:  # noqa: BLE001 — capture any surface error
            result.errors.append(str(error))
            result.status = ExecutiveStatus.FAILED
            result.final_message = f"executive engine error: {error}"
            self._enter_phase(state, timeline, result, ExecutiveStatus.FAILED, result.final_message)

        self._finalize(result, session, timeline, request)
        return result

    # ── helpers ──
    def _enter_phase(
        self, state: ExecutiveState, timeline: ExecutiveTimeline, result: ExecutiveResult,
        phase: ExecutiveStatus, note: str,
    ) -> None:
        state.transition(phase, note=note)
        timeline.append(phase, note)
        result.status = phase
        self._logger.log(request_id=state.request_id, phase=phase, message=note)

    def _run_steps(
        self,
        request: ExecutiveRequest,
        task: AnalyzedTask,
        goal: AnalyzedGoal,
        risk: RiskAssessment,
        plan: ExecutionPlan,
        timeline: ExecutiveTimeline,
    ) -> List[StepResult]:
        results: List[StepResult] = []
        prior_outputs: List[Dict[str, Any]] = []
        for step in plan.steps:
            brain = self._brains.get(step.brain_id)
            if brain is None:
                results.append(self._make_failure_result(step, "brain not found in registry"))
                continue

            # dependency guard: if any dependency failed, skip this step
            failed_deps = [
                dep for dep in step.depends_on
                if any(prior.order == dep and prior.status is StepStatus.FAILED for prior in results)
            ]
            if failed_deps:
                results.append(StepResult(
                    step_id=step.step_id, order=step.order, brain_id=step.brain_id,
                    status=StepStatus.SKIPPED, output={"skipped_because": failed_deps},
                    confidence=0.0, latency_ms=0.0, attempts=0,
                    reasoning=[f"skipped due to failed dependencies: {failed_deps}"],
                ))
                continue

            context = self._context.assemble(request, task, goal, risk, prior_step_outputs=prior_outputs)
            brain_request = BrainRequest(
                request_id=request.request_id,
                action=step.action,
                inputs=step.inputs,
                context=context,
                step_id=step.step_id,
                correlation_id=request.correlation_id,
            )
            start = time.perf_counter()
            try:
                response = brain.execute(brain_request)
            except Exception as error:  # noqa: BLE001 — brain-level protection
                results.append(self._make_failure_result(step, str(error), latency_ms=(time.perf_counter() - start) * 1000.0))
                self._events.publish("step.failed", {
                    "request_id": request.request_id, "step_id": step.step_id, "error": str(error),
                })
                continue

            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            status = self._map_brain_status(response.status)
            result = StepResult(
                step_id=step.step_id, order=step.order, brain_id=step.brain_id,
                status=status,
                output=dict(response.output or {}),
                confidence=float(response.confidence or 0.0),
                latency_ms=latency_ms,
                attempts=1,
                errors=list(response.errors or []),
                reasoning=list(response.reasoning or []),
            )
            results.append(result)
            prior_outputs.append({
                "step_id": step.step_id, "brain_id": step.brain_id,
                "output": result.output, "confidence": result.confidence,
            })
            timeline.append(
                ExecutiveStatus.EXECUTING,
                f"step {step.order} · {step.brain_id} → {status.value}",
                details={"latency_ms": latency_ms, "confidence": result.confidence},
            )
            self._events.publish("step.completed", {
                "request_id": request.request_id, "step_id": step.step_id, "status": status.value,
                "brain_id": step.brain_id, "confidence": result.confidence,
            })
        return results

    def _make_failure_result(self, step: ExecutionStep, error: str, *, latency_ms: float = 0.0) -> StepResult:
        return StepResult(
            step_id=step.step_id, order=step.order, brain_id=step.brain_id,
            status=StepStatus.FAILED, output={}, confidence=0.0,
            latency_ms=latency_ms, attempts=1, errors=[error],
            reasoning=[f"brain execution failed: {error}"],
        )

    def _map_brain_status(self, raw: str) -> StepStatus:
        mapping = {
            "completed": StepStatus.COMPLETED,
            "failed": StepStatus.FAILED,
            "needs_review": StepStatus.NEEDS_REVIEW,
            "skipped": StepStatus.SKIPPED,
        }
        return mapping.get((raw or "").lower(), StepStatus.COMPLETED)

    def _aggregate_output(
        self,
        results: List[StepResult],
        task: AnalyzedTask,
        goal: AnalyzedGoal,
        plan: ExecutionPlan,
    ) -> Dict[str, Any]:
        return {
            "category": task.category.value,
            "primary_goal": goal.primary_goal,
            "strategy": plan.strategy.value,
            "steps": [
                {
                    "order": step.order,
                    "brain_id": step.brain_id,
                    "status": step.status.value,
                    "confidence": step.confidence,
                    "output": step.output,
                } for step in results
            ],
            "success_criteria": goal.success_criteria,
            "kpis": [kpi.model_dump() for kpi in goal.kpis],
        }

    def _finalize(
        self,
        result: ExecutiveResult,
        session,
        timeline: ExecutiveTimeline,
        request: ExecutiveRequest,
    ) -> None:
        from datetime import datetime, timezone
        result.timeline = timeline.snapshot()
        result.events = self._events.tail(limit=100)
        result.completed_at = datetime.now(timezone.utc)
        self._runs[result.run_id] = result
        session.record(result)
        # persist a memory tag for the run (best-effort)
        self._memory.put(
            "runs", result.run_id,
            {
                "request_id": result.request_id,
                "status": result.status.value,
                "confidence": result.confidence,
                "final_message": result.final_message,
            },
            tags=[result.status.value],
        )
        self._context.snapshot_learning(
            request, key=f"run:{result.run_id}",
            value={"status": result.status.value, "confidence": result.confidence},
            tags=["run", result.status.value],
        )
        self._logger.log(
            request_id=result.request_id, phase=result.status,
            message=f"finalised · status={result.status.value} · confidence={result.confidence}",
        )


# ─── module-level singleton ────────────────────────────────────────────────
import threading
_engine_lock = threading.Lock()
_engine_singleton: Optional[ExecutiveEngine] = None


def get_engine() -> ExecutiveEngine:
    global _engine_singleton
    if _engine_singleton is None:
        with _engine_lock:
            if _engine_singleton is None:
                _engine_singleton = ExecutiveEngine()
    return _engine_singleton


def reset_engine() -> None:
    """For tests only."""
    global _engine_singleton
    with _engine_lock:
        _engine_singleton = None
