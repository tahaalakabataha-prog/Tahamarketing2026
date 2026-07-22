"""
Executive Intelligence — Decision Engine.

The Executive delegates every yes/no fork to the DecisionEngine so the
rules that drive branching are testable in isolation. Five kinds of
decisions live here:

  · should_execute(plan, risk)              → run vs. dry_run vs. abort
  · should_retry(quality, attempts)         → retry vs. accept
  · needs_human_approval(risk, quality)     → human vs. auto
  · pick_terminal_status(quality, ...)      → COMPLETED / NEEDS_REVIEW / FAILED
  · choose_final_message(...)               → user-facing summary
"""
from __future__ import annotations

from typing import List, Optional

from .config import ExecutiveSettings, get_settings
from .contracts import (
    ApprovalDecision,
    ApprovalStatus,
    ExecutionPlan,
    ExecutiveRequest,
    ExecutiveStatus,
    QualityReport,
    RiskAssessment,
    RiskLevel,
    StepResult,
    StepStatus,
)


class DecisionEngine:
    def __init__(self, settings: Optional[ExecutiveSettings] = None) -> None:
        self._settings = settings or get_settings()

    # ── settings passthrough for tests ──
    @property
    def settings(self) -> ExecutiveSettings:
        return self._settings

    # ── decision 1: run or not ──
    def should_execute(self, plan: ExecutionPlan, risk: RiskAssessment, request: ExecutiveRequest) -> bool:
        if request.dry_run or self._settings.dry_run_default:
            return False
        if not plan.steps:
            return False
        if risk.overall is RiskLevel.CRITICAL:
            return False
        return True

    # ── decision 2: retry? ──
    def should_retry(self, quality: QualityReport, attempts: int) -> bool:
        if attempts >= self._settings.max_retry_attempts + 1:
            return False
        if quality.overall_score >= self._settings.retry_on_quality_below:
            return False
        return True

    # ── decision 3: approval routing ──
    def approve(
        self,
        quality: QualityReport,
        risk: RiskAssessment,
        steps: List[StepResult],
    ) -> ApprovalDecision:
        if quality.overall_score < self._settings.reject_below_threshold:
            return ApprovalDecision(
                status=ApprovalStatus.REJECTED,
                approver="executive",
                reasons=[f"quality {quality.overall_score:.1f} < reject_threshold {self._settings.reject_below_threshold}"],
            )
        if self._settings.require_human_approval_for_high_risk and risk.overall in (RiskLevel.HIGH, RiskLevel.CRITICAL):
            return ApprovalDecision(
                status=ApprovalStatus.NEEDS_REVIEW,
                approver="executive",
                reasons=[f"risk={risk.overall.value} requires human approval"],
            )
        if quality.overall_score >= self._settings.auto_approve_threshold and not any(
            step.status is StepStatus.FAILED for step in steps
        ):
            return ApprovalDecision(
                status=ApprovalStatus.AUTO_APPROVED,
                approver="executive",
                reasons=[f"quality {quality.overall_score:.1f} ≥ auto_approve_threshold"],
            )
        if quality.meets_threshold:
            return ApprovalDecision(
                status=ApprovalStatus.APPROVED,
                approver="executive",
                reasons=[f"quality {quality.overall_score:.1f} ≥ threshold"],
            )
        return ApprovalDecision(
            status=ApprovalStatus.NEEDS_REVIEW,
            approver="executive",
            reasons=[f"quality {quality.overall_score:.1f} below threshold"],
        )

    # ── decision 4: terminal status ──
    def terminal_status(
        self,
        approval: ApprovalDecision,
        quality: QualityReport,
        steps: List[StepResult],
        errors: List[str],
    ) -> ExecutiveStatus:
        if approval.status is ApprovalStatus.REJECTED:
            return ExecutiveStatus.REJECTED
        any_failed = any(step.status is StepStatus.FAILED for step in steps)
        if any_failed and quality.overall_score < self._settings.reject_below_threshold:
            return ExecutiveStatus.FAILED
        if errors and quality.overall_score < self._settings.quality_threshold:
            return ExecutiveStatus.FAILED
        if approval.status is ApprovalStatus.NEEDS_REVIEW:
            return ExecutiveStatus.NEEDS_REVIEW
        return ExecutiveStatus.COMPLETED

    # ── decision 5: user-facing message ──
    def final_message(
        self,
        status: ExecutiveStatus,
        approval: ApprovalDecision,
        quality: QualityReport,
    ) -> str:
        if status is ExecutiveStatus.COMPLETED and approval.status is ApprovalStatus.AUTO_APPROVED:
            return f"تم الإنجاز باعتماد تلقائي (جودة {quality.overall_score:.1f}%)."
        if status is ExecutiveStatus.COMPLETED:
            return f"تم الإنجاز (جودة {quality.overall_score:.1f}%)."
        if status is ExecutiveStatus.NEEDS_REVIEW:
            return "المهمة اكتملت لكن تحتاج مراجعة قبل الاعتماد النهائي."
        if status is ExecutiveStatus.REJECTED:
            return "تم رفض النتيجة تلقائيًا لعدم استيفاء معايير الجودة."
        if status is ExecutiveStatus.FAILED:
            return "فشل التنفيذ. راجع الأخطاء المفصّلة."
        return "قيد المعالجة."
