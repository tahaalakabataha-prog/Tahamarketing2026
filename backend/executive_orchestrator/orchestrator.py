"""
Executive Orchestrator — main orchestrator class.

Ties the pieces together on top of the framework's existing
`CollaborationEngine`:

    analysers → BrainSelector → DependencyPlanner
              → BrainManager.collaborate(...) (per wave, parallel=True)
              → ReportSynthesizer → OrchestrationReport

Everything the framework already knows how to do is reused —
this class only owns *coordination*.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import List, Optional

from brain_framework import BrainManager, CollaborationRequest, get_manager
from executive.analyzers import RiskAnalyzer, TaskAnalyzer
from executive.contracts import AnalyzedTask, ExecutiveRequest, RiskAssessment

from .contracts import (
    BrainSelection,
    ExecutionWave,
    OrchestrationReport,
    OrchestrationRequest,
    TimelineEvent,
    WaveResult,
)
from .dependency_planner import DEFAULT_DEPENDENCIES, DependencyPlanner
from .selector import BrainSelector
from .synthesizer import ReportSynthesizer


class ExecutiveOrchestrator:
    """Multi-brain orchestrator built on the framework's collaboration engine."""

    def __init__(
        self,
        *,
        manager: Optional[BrainManager] = None,
        selector: Optional[BrainSelector] = None,
        planner: Optional[DependencyPlanner] = None,
        synthesizer: Optional[ReportSynthesizer] = None,
        task_analyzer: Optional[TaskAnalyzer] = None,
        risk_analyzer: Optional[RiskAnalyzer] = None,
    ) -> None:
        self._manager = manager or get_manager()
        self._selector = selector or BrainSelector(self._manager)
        self._planner = planner or DependencyPlanner(DEFAULT_DEPENDENCIES)
        self._synthesizer = synthesizer or ReportSynthesizer()
        self._task_analyzer = task_analyzer or TaskAnalyzer()
        self._risk_analyzer = risk_analyzer or RiskAnalyzer()

    # ── main entrypoint ──
    def orchestrate(self, request: OrchestrationRequest) -> OrchestrationReport:
        report = OrchestrationReport(
            request_id=request.request_id,
            objective=request.objective,
            action=request.action,
            task_category="unknown",
            task_intent="unknown",
        )
        started_perf = time.perf_counter()
        report.timeline.append(TimelineEvent(
            kind="start",
            message=f"orchestration started for objective='{request.objective[:80]}'",
            details={"action": request.action},
        ))

        # ── 1. analyse ──
        analyzed, risk = self._analyse(request, report)

        # ── 2. select brains ──
        selections = self._select(analyzed, request, report)
        report.selections = selections
        report.selected_brains = [s.brain_id for s in selections if s.included]

        if not report.selected_brains:
            report.errors.append("no brains selected")
            report.timeline.append(TimelineEvent(
                kind="error", message="no brains selected for this task",
            ))
            report.finished_at = datetime.now(timezone.utc)
            report.duration_ms = round((time.perf_counter() - started_perf) * 1000.0, 2)
            return report

        # ── 3. plan waves ──
        waves = self._planner.plan(
            report.selected_brains, force_sequential=request.force_sequential,
        )
        report.waves = waves
        report.timeline.append(TimelineEvent(
            kind="plan_waves",
            message=f"planned {len(waves)} wave(s)",
            details={"waves": [{"index": w.index, "brains": w.brain_ids,
                                "parallel": w.parallel} for w in waves]},
        ))

        # ── 4. execute waves ──
        all_participants = []
        for wave in waves:
            wave_result = self._execute_wave(request, wave)
            report.wave_results.append(wave_result)
            all_participants.extend(wave_result.participants)
            report.timeline.append(TimelineEvent(
                kind="wave_end",
                message=(f"wave {wave.index} completed — {len(wave_result.participants)} "
                         f"brain(s), winner={wave_result.winner_brain_id}"),
                details={"wave_index": wave.index,
                         "duration_ms": wave_result.duration_ms,
                         "conflicts": wave_result.conflicts},
            ))

        # ── 5. per-brain roll-up ──
        for p in all_participants:
            report.per_brain_confidence[p.brain_id] = p.confidence
            report.per_brain_status[p.brain_id] = p.status
            report.per_brain_latency_ms[p.brain_id] = p.latency_ms
            sources = p.output.get("sources") if isinstance(p.output, dict) else None
            if isinstance(sources, list):
                report.per_brain_sources[p.brain_id] = [s for s in sources
                                                        if isinstance(s, dict)]

        # ── 6. synthesise ──
        synthesis = self._synthesizer.synthesize(
            objective=request.objective, action=request.action,
            participants=all_participants,
            use_ai=request.require_synthesis,
            correlation_id=request.correlation_id,
        )
        report.executive_summary = synthesis["executive_summary"]
        report.merged_output = synthesis["merged_output"]
        report.unified_sources = synthesis["unified_sources"]
        report.conflicts = synthesis["conflicts"]
        report.final_confidence = synthesis["final_confidence"]
        report.synthesis_used_ai = synthesis["synthesis_used_ai"]
        report.synthesis_provider = synthesis["synthesis_provider"]
        report.synthesis_model = synthesis["synthesis_model"]
        report.timeline.append(TimelineEvent(
            kind="synthesis",
            message=f"executive report synthesised (ai={synthesis['synthesis_used_ai']}, "
                    f"provider={synthesis['synthesis_provider']})",
            details={"final_confidence": synthesis["final_confidence"],
                     "conflict_count": len(synthesis["conflicts"])},
        ))

        # ── 7. finalise ──
        report.finished_at = datetime.now(timezone.utc)
        report.duration_ms = round((time.perf_counter() - started_perf) * 1000.0, 2)
        report.reasoning.append(
            f"analysed → selected {len(report.selected_brains)} brain(s) → "
            f"executed {len(waves)} wave(s) → final_confidence={report.final_confidence:.2f}"
        )
        report.timeline.append(TimelineEvent(
            kind="done", message="orchestration complete",
            details={"final_confidence": report.final_confidence,
                     "duration_ms": report.duration_ms},
        ))
        return report

    # ── internals ──────────────────────────────────────────────────────────
    def _analyse(
        self, request: OrchestrationRequest, report: OrchestrationReport,
    ) -> tuple[AnalyzedTask, RiskAssessment]:
        exec_request = ExecutiveRequest(
            request_id=request.request_id,
            objective=request.objective,
            context=dict(request.context),
        )
        task = self._task_analyzer.analyze(exec_request)
        risk = self._risk_analyzer.analyze(exec_request, task)
        report.task_category = task.category.value
        report.task_intent = task.detected_intent
        report.required_capabilities = list(task.required_capabilities)
        report.risk_level = risk.overall.value
        report.timeline.append(TimelineEvent(
            kind="analysis",
            message=(f"category={task.category.value}, "
                     f"intent={task.detected_intent}, "
                     f"risk={risk.overall.value}"),
            details={"complexity": task.complexity_score,
                     "ambiguity": task.ambiguity_score,
                     "keywords": task.keywords},
        ))
        return task, risk

    def _select(
        self, task: AnalyzedTask, request: OrchestrationRequest,
        report: OrchestrationReport,
    ) -> List[BrainSelection]:
        selections = self._selector.select(
            task, include=request.include_brains, exclude=request.exclude_brains,
            max_brains=request.max_brains,
        )
        included = [s.brain_id for s in selections if s.included]
        report.timeline.append(TimelineEvent(
            kind="selection",
            message=f"selected {len(included)} brain(s)",
            details={"included": included,
                     "considered": [s.brain_id for s in selections]},
        ))
        return selections

    def _execute_wave(
        self, request: OrchestrationRequest, wave: ExecutionWave,
    ) -> WaveResult:
        started_at = datetime.now(timezone.utc)
        started_perf = time.perf_counter()
        collab_request = CollaborationRequest(
            action=request.action,
            inputs=dict(request.inputs) or {"question": request.objective},
            context=dict(request.context),
            participants=list(wave.brain_ids),
            strategy="aggregate",
            parallel=wave.parallel,
            correlation_id=request.correlation_id or request.request_id,
        )
        result = self._manager.collaborate(collab_request)
        finished_at = datetime.now(timezone.utc)
        duration_ms = round((time.perf_counter() - started_perf) * 1000.0, 2)
        return WaveResult(
            wave_index=wave.index,
            brain_ids=list(wave.brain_ids),
            parallel=wave.parallel,
            strategy=result.strategy,
            started_at=started_at,
            finished_at=finished_at,
            duration_ms=duration_ms,
            participants=list(result.participants),
            winner_brain_id=result.winner_brain_id,
            conflicts=list(result.conflicts),
        )


# ── module-level singleton (lazily created) ──────────────────────────────
_lock = threading.Lock()
_singleton: Optional[ExecutiveOrchestrator] = None


def default_orchestrator() -> ExecutiveOrchestrator:
    """Return the process-wide orchestrator (created on first call)."""
    global _singleton
    with _lock:
        if _singleton is None:
            _singleton = ExecutiveOrchestrator()
        return _singleton
