"""
Executive Intelligence — Quality subsystem.

Four collaborating pieces:

  · ResultEvaluator   — scores a single StepResult (0..100).
  · QualityController — aggregates step scores into a QualityReport.
  · RetryController   — decides which steps to retry + prepares them.
  · ApprovalEngine    — takes a QualityReport + risk → ApprovalDecision.

Every scoring rule here is deterministic. AI-based evaluation can be
layered on later without touching the surface (each class exposes a
stable API).
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .config import ExecutiveSettings, get_settings
from .contracts import (
    ApprovalDecision,
    ApprovalStatus,
    ExecutionPlan,
    ExecutionStep,
    QualityIssue,
    QualityReport,
    RiskAssessment,
    RiskLevel,
    StepResult,
    StepStatus,
)
from .decision import DecisionEngine


# ─── ResultEvaluator ──────────────────────────────────────────────────────
class ResultEvaluator:
    """Scores a single StepResult 0..100 based on:
    · brain-reported confidence (0..1 → weight 50%)
    · status (25%)
    · presence of output (15%)
    · absence of errors (10%)
    """

    def evaluate(self, step: StepResult) -> Tuple[float, List[QualityIssue]]:
        issues: List[QualityIssue] = []
        confidence_score = max(0.0, min(1.0, step.confidence)) * 50.0

        status_score = 0.0
        if step.status is StepStatus.COMPLETED:
            status_score = 25.0
        elif step.status is StepStatus.NEEDS_REVIEW:
            status_score = 15.0
        elif step.status is StepStatus.SKIPPED:
            status_score = 5.0
            issues.append(QualityIssue(step_id=step.step_id, severity=RiskLevel.LOW,
                                       message="step was skipped"))
        else:
            issues.append(QualityIssue(step_id=step.step_id, severity=RiskLevel.HIGH,
                                       message=f"step ended with status {step.status.value}"))

        output_score = 15.0 if step.output else 0.0
        if not step.output:
            issues.append(QualityIssue(step_id=step.step_id, severity=RiskLevel.MEDIUM,
                                       message="step produced no output"))

        error_score = 10.0 if not step.errors else 0.0
        for message in step.errors:
            issues.append(QualityIssue(step_id=step.step_id, severity=RiskLevel.MEDIUM, message=message))

        return round(confidence_score + status_score + output_score + error_score, 2), issues


# ─── QualityController ────────────────────────────────────────────────────
class QualityController:
    def __init__(
        self,
        *,
        evaluator: Optional[ResultEvaluator] = None,
        settings: Optional[ExecutiveSettings] = None,
    ) -> None:
        self._evaluator = evaluator or ResultEvaluator()
        self._settings = settings or get_settings()

    def evaluate(self, steps: List[StepResult]) -> QualityReport:
        per_step: Dict[str, float] = {}
        issues: List[QualityIssue] = []
        total = 0.0
        for step in steps:
            score, step_issues = self._evaluator.evaluate(step)
            per_step[step.step_id] = score
            issues.extend(step_issues)
            total += score
        overall = round(total / max(1, len(steps)), 2)
        threshold = self._settings.quality_threshold
        return QualityReport(
            overall_score=overall,
            per_step_score=per_step,
            issues=issues,
            meets_threshold=overall >= threshold,
            threshold=threshold,
        )


# ─── RetryController ──────────────────────────────────────────────────────
class RetryController:
    def __init__(
        self,
        *,
        decision_engine: Optional[DecisionEngine] = None,
        settings: Optional[ExecutiveSettings] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._decision = decision_engine or DecisionEngine(self._settings)

    def should_retry(self, quality: QualityReport, attempts: int) -> bool:
        return self._decision.should_retry(quality, attempts)

    def select_retry_steps(
        self, plan: ExecutionPlan, results: List[StepResult], quality: QualityReport,
    ) -> List[ExecutionStep]:
        """
        Return the ExecutionStep instances that should be re-run: any step
        with per-step score below the retry threshold, or that failed
        outright.
        """
        low_ids = {
            step_id for step_id, score in quality.per_step_score.items()
            if score < self._settings.retry_on_quality_below
        }
        failed_ids = {result.step_id for result in results if result.status is StepStatus.FAILED}
        target = low_ids | failed_ids
        return [step for step in plan.steps if step.step_id in target]


# ─── ApprovalEngine ───────────────────────────────────────────────────────
class ApprovalEngine:
    def __init__(
        self,
        *,
        decision_engine: Optional[DecisionEngine] = None,
        settings: Optional[ExecutiveSettings] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._decision = decision_engine or DecisionEngine(self._settings)

    def approve(
        self, quality: QualityReport, risk: RiskAssessment, results: List[StepResult],
    ) -> ApprovalDecision:
        return self._decision.approve(quality, risk, results)

    def override(self, previous: ApprovalDecision, *, human_status: ApprovalStatus, reason: str) -> ApprovalDecision:
        """Human operator override — always allowed."""
        combined_reasons = list(previous.reasons) + [f"human override: {reason}"]
        return ApprovalDecision(
            status=human_status, approver="human", reasons=combined_reasons,
        )
