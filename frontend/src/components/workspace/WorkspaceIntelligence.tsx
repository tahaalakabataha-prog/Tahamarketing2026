import { NavLink } from 'react-router-dom'
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  ChevronLeft,
  Clock,
  Cpu,
  Database,
  History,
  Lightbulb,
  ListChecks,
  Loader2,
  Rocket,
  Sparkles,
  TrendingUp,
  XCircle,
} from 'lucide-react'
import { Card } from '../ui/Card'
import { EmptyState } from '../ui/EmptyState'
import { StatusBadge } from '../ui/StatusBadge'
import type { ExecutionStatus, WorkspaceResult } from '../../lib/workspace-context'

/* ────────────────────────────────────────────────────────────── */
/*  1. Execution Status Timeline                                  */
/* ────────────────────────────────────────────────────────────── */

const STEP_ORDER: ExecutionStatus[] = ['analyzing', 'executing', 'completed']

function statusIndex(current: ExecutionStatus): number {
  if (current === 'failed' || current === 'needs_review') return 2
  return STEP_ORDER.indexOf(current === 'idle' ? 'analyzing' : current)
}

export function ExecutionStatusTimeline({ status }: { status: ExecutionStatus }) {
  const currentIndex = statusIndex(status)
  const isFailed = status === 'failed'
  const isReview = status === 'needs_review'
  const isIdle = status === 'idle'
  const isCompleted = status === 'completed'

  return (
    <div className="exec-timeline" data-testid="workspace-execution-timeline">
      {STEP_ORDER.map((step, index) => {
        const done = !isIdle && (index < currentIndex || (isCompleted && index === currentIndex))
        const active = !isIdle && !isCompleted && index === currentIndex
        const state = isFailed && index === currentIndex
          ? 'failed'
          : isReview && index === currentIndex
            ? 'review'
            : done
              ? 'done'
              : active
                ? 'active'
                : 'idle'
        const Icon =
          state === 'failed'
            ? XCircle
            : state === 'review'
              ? AlertCircle
              : state === 'done'
                ? CheckCircle2
                : state === 'active'
                  ? Loader2
                  : Clock
        const label =
          step === 'analyzing' ? 'قيد التحليل' : step === 'executing' ? 'قيد التنفيذ' : 'اكتمل'
        return (
          <div
            key={step}
            className={`exec-timeline__step exec-timeline__step--${state}`}
            data-testid={`workspace-execution-step-${step}`}
          >
            <span className="exec-timeline__icon">
              <Icon size={16} strokeWidth={2} className={state === 'active' ? 'spin' : ''} />
            </span>
            <div>
              <strong>{label}</strong>
              <small>
                {state === 'done'
                  ? 'تمّت بنجاح'
                  : state === 'active'
                    ? 'جارٍ الآن...'
                    : state === 'failed'
                      ? 'حدث خطأ في هذه المرحلة'
                      : state === 'review'
                        ? 'مخرجات تحتاج مراجعتك'
                        : 'بانتظار البدء'}
              </small>
            </div>
          </div>
        )
      })}
    </div>
  )
}

/* ────────────────────────────────────────────────────────────── */
/*  2. Executive Summary                                          */
/* ────────────────────────────────────────────────────────────── */

export function ExecutiveSummary({
  result,
  status,
  lastRunAt,
}: {
  result: WorkspaceResult | null
  status: ExecutionStatus
  lastRunAt: string | null
}) {
  if (!result) {
    return (
      <Card
        title="الملخص التنفيذي"
        subtitle="أهم مخرجات آخر مهمة موحّدة"
        testId="workspace-executive-summary-card"
      >
        <EmptyState
          icon={Sparkles}
          title="لا يوجد ملخص بعد"
          description="بعد أول تشغيل ستجد هنا: النية الرئيسية + القرار + الثقة + الخطوة التالية."
          testId="workspace-executive-summary-empty"
        />
      </Card>
    )
  }

  const confidence = Math.round(
    ((result.analysis.confidence ?? 0) + (result.recommendations.confidence ?? 0)) / 2,
  )
  const needsReview = status === 'needs_review' || confidence < 60
  const primary =
    result.pipeline.primary_intent ?? result.pipeline.task_type ?? 'مسار موحّد'
  const nextAction = result.next_steps[0] ?? result.recommendations.next_actions[0] ?? '—'
  const failed = result.errors.length > 0 || status === 'failed'

  return (
    <Card
      title="الملخص التنفيذي"
      subtitle={lastRunAt ? `آخر تشغيل: ${formatTimeAgo(lastRunAt)}` : 'أهم مخرجات آخر مهمة موحّدة'}
      testId="workspace-executive-summary-card"
    >
      <div className="exec-summary" data-testid="workspace-executive-summary">
        <div className="exec-summary__row">
          <span className="exec-summary__label">النية الرئيسية</span>
          <strong data-testid="exec-summary-primary-intent">{primary}</strong>
        </div>
        <div className="exec-summary__row">
          <span className="exec-summary__label">القرار</span>
          <strong data-testid="exec-summary-decision">
            {result.recommendations.decision || result.growth_plan.decision || '—'}
          </strong>
        </div>
        <div className="exec-summary__row">
          <span className="exec-summary__label">مستوى الثقة</span>
          <span className="exec-summary__confidence" data-testid="exec-summary-confidence">
            <span
              className={`confidence-dot confidence-dot--${confidence >= 75 ? 'high' : confidence >= 55 ? 'mid' : 'low'}`}
              aria-hidden
            />
            <strong>{confidence}%</strong>
          </span>
        </div>
        <div className="exec-summary__row">
          <span className="exec-summary__label">الخطوة التالية</span>
          <strong data-testid="exec-summary-next-action">{nextAction}</strong>
        </div>
        <div className="exec-summary__badges" data-testid="exec-summary-badges">
          {failed ? (
            <StatusBadge label="بعض المسارات فشلت" tone="error" testId="exec-summary-badge-failed" />
          ) : null}
          {needsReview ? (
            <StatusBadge label="يحتاج مراجعة" tone="pending" testId="exec-summary-badge-review" />
          ) : null}
          {!failed && !needsReview ? (
            <StatusBadge label="مسار نظيف" tone="active" testId="exec-summary-badge-clean" />
          ) : null}
        </div>
      </div>
    </Card>
  )
}

/* ────────────────────────────────────────────────────────────── */
/*  3. Platform Snapshot                                          */
/* ────────────────────────────────────────────────────────────── */

type SnapshotProps = {
  health: { status: string; service: string } | null
  activeProviders: number
  totalKnowledge: number
  duplicateKnowledge: number
  completedProcesses: number
  failedProcesses: number
  lastProcessName: string | null
  loading: boolean
}

export function PlatformSnapshot({
  health,
  activeProviders,
  totalKnowledge,
  duplicateKnowledge,
  completedProcesses,
  failedProcesses,
  lastProcessName,
  loading,
}: SnapshotProps) {
  const items = [
    {
      key: 'system',
      icon: health?.status === 'ok' ? CheckCircle2 : AlertCircle,
      tone: health?.status === 'ok' ? 'active' : 'pending',
      label: 'صحة النظام',
      value: loading ? 'جارٍ الفحص...' : health?.status === 'ok' ? 'يعمل بشكل طبيعي' : 'يحتاج تحقق',
    },
    {
      key: 'providers',
      icon: Cpu,
      tone: activeProviders > 0 ? 'active' : 'pending',
      label: 'مزودو الذكاء',
      value: `${activeProviders} مزوّد مفعّل`,
    },
    {
      key: 'knowledge',
      icon: Database,
      tone: duplicateKnowledge > 0 ? 'pending' : 'active',
      label: 'قاعدة المعرفة',
      value:
        duplicateKnowledge > 0
          ? `${totalKnowledge} عنصر · ${duplicateKnowledge} تكرار`
          : `${totalKnowledge} عنصر · نظيفة`,
    },
    {
      key: 'processes',
      icon: ListChecks,
      tone: failedProcesses > 0 ? 'error' : 'active',
      label: 'العمليات',
      value:
        failedProcesses > 0
          ? `${completedProcesses} مكتملة · ${failedProcesses} متعثّرة`
          : `${completedProcesses} مكتملة`,
    },
    {
      key: 'last-process',
      icon: History,
      tone: 'active',
      label: 'آخر عملية',
      value: lastProcessName ?? 'لا توجد تشغيلات بعد',
    },
  ] as const

  return (
    <Card
      title="لقطة الآن"
      subtitle="حالة النظام والمعرفة والعمليات في نظرة واحدة"
      testId="workspace-platform-snapshot-card"
    >
      <div className="snapshot-grid" data-testid="workspace-platform-snapshot">
        {items.map((item) => {
          const Icon = item.icon
          return (
            <div
              className={`snapshot-item snapshot-item--${item.tone}`}
              key={item.key}
              data-testid={`workspace-snapshot-item-${item.key}`}
            >
              <span className="snapshot-item__icon" aria-hidden><Icon size={18} strokeWidth={1.7} /></span>
              <div>
                <p className="snapshot-item__label">{item.label}</p>
                <p className="snapshot-item__value">{item.value}</p>
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}

/* ────────────────────────────────────────────────────────────── */
/*  4. Resume Card — "تابع من حيث توقفت"                          */
/* ────────────────────────────────────────────────────────────── */

type ResumableProcess = {
  process_id: string
  name: string
  current_state: string
  last_run: { state: string; completed_at: string | null; updated_at: string; failed_capabilities: string[] } | null
}

export function ResumeCard({
  resumable,
  lastResult,
}: {
  resumable: ResumableProcess | null
  lastResult: WorkspaceResult | null
}) {
  if (!resumable && !lastResult) return null

  const useResult = !!lastResult && !resumable
  const title = useResult ? 'استكمل من آخر نتيجة' : 'تابع من حيث توقفت'
  const description = useResult
    ? `آخر مهمة موحّدة اكتملت — قرارك: ${lastResult.recommendations.decision || lastResult.growth_plan.decision || '—'}.`
    : resumable
      ? `${resumable.name} — الحالة الحالية: ${resumable.current_state}${resumable.last_run?.failed_capabilities.length ? ' · فشل في ' + resumable.last_run.failed_capabilities.length + ' قدرة' : ''}.`
      : ''
  const target = useResult ? '/intelligence/growth' : '/operations/processes'

  return (
    <Card
      title={title}
      subtitle="استعادة سريعة لسياق العمل السابق"
      testId="workspace-resume-card"
    >
      <div className="resume-body" data-testid="workspace-resume-body">
        <span className="resume-body__icon" aria-hidden>
          <History size={22} strokeWidth={1.6} />
        </span>
        <div className="resume-body__text">
          <p className="resume-body__title" data-testid="workspace-resume-title">{description}</p>
          <p className="resume-body__hint" data-testid="workspace-resume-hint">
            سياقك محفوظ محليًا داخل مساحة العمل — لن يُفقد عند التنقّل أو التحديث.
          </p>
        </div>
        <NavLink
          to={target}
          className="ui-button ui-button--secondary ui-button--sm"
          data-testid="workspace-resume-button"
        >
          <ChevronLeft size={14} className="rtl-flip" />
          <span>{useResult ? 'راجع خطة النمو' : 'افتح إجراءات العمل'}</span>
        </NavLink>
      </div>
    </Card>
  )
}

/* ────────────────────────────────────────────────────────────── */
/*  5. Smart Suggestions                                          */
/* ────────────────────────────────────────────────────────────── */

export type SmartSuggestion = {
  id: string
  title: string
  reason: string
  icon: typeof Lightbulb
  tone: 'info' | 'warning' | 'success'
  path?: string
}

type SuggestionInputs = {
  activeProviders: number
  duplicateKnowledge: number
  orphanKnowledge: number
  failedProcesses: number
  lastResult: WorkspaceResult | null
  status: ExecutionStatus
}

/**
 * Pure client-side heuristic — uses ONLY the data already loaded from the
 * platform + workspace context. No external AI provider is called.
 */
export function deriveSuggestions({
  activeProviders,
  duplicateKnowledge,
  orphanKnowledge,
  failedProcesses,
  lastResult,
  status,
}: SuggestionInputs): SmartSuggestion[] {
  const suggestions: SmartSuggestion[] = []

  if (activeProviders === 0) {
    suggestions.push({
      id: 'enable-provider',
      title: 'فعّل مزوّد ذكاء واحدًا على الأقل',
      reason: 'لا توجد مزودات مفعّلة الآن — تفعيل مزوّد سيفتح كامل قدرات المسار الموحّد.',
      icon: Cpu,
      tone: 'warning',
      path: '/control-center/ai-providers',
    })
  }

  if (failedProcesses > 0) {
    suggestions.push({
      id: 'retry-failed',
      title: `راجع ${failedProcesses} عملية متعثّرة`,
      reason: 'هناك عمليات فشلت — راجع أسباب الفشل قبل تشغيل عمليات جديدة على نفس القدرة.',
      icon: AlertCircle,
      tone: 'warning',
      path: '/operations/processes',
    })
  }

  if (duplicateKnowledge > 0) {
    suggestions.push({
      id: 'fix-duplicates',
      title: `نظّف ${duplicateKnowledge} تكرار في المعرفة`,
      reason: 'تكرارات المعرفة تخلط استنتاجات المسار الموحّد — تنظيفها يرفع دقة المخرجات.',
      icon: Database,
      tone: 'info',
      path: '/operations/knowledge',
    })
  }

  if (orphanKnowledge > 0) {
    suggestions.push({
      id: 'orphan-knowledge',
      title: `اربط ${orphanKnowledge} عنصر معرفة غير مرتبط`,
      reason: 'العناصر غير المرتبطة لا يصل إليها المسار التحليلي — ربطها يحسّن التوصيات.',
      icon: Lightbulb,
      tone: 'info',
      path: '/operations/knowledge',
    })
  }

  if (lastResult) {
    const avgConfidence = Math.round(
      ((lastResult.analysis.confidence ?? 0) + (lastResult.recommendations.confidence ?? 0)) / 2,
    )
    if (avgConfidence < 60) {
      suggestions.push({
        id: 'low-confidence',
        title: 'التوصية الأخيرة بحاجة لمراجعتك',
        reason: `مستوى الثقة الحالي ${avgConfidence}% — راجع مدخلات الطلب أو أضف بيانات معرفة قبل إعادة التشغيل.`,
        icon: AlertCircle,
        tone: 'warning',
        path: '/intelligence/growth',
      })
    }
    const nextAction = lastResult.next_steps[0] ?? lastResult.recommendations.next_actions[0]
    if (nextAction) {
      suggestions.push({
        id: 'next-step',
        title: `الخطوة التالية: ${nextAction}`,
        reason: 'اقتُرحت مباشرة من مخرجات المسار الموحّد الأخير.',
        icon: Rocket,
        tone: 'success',
        path: '/intelligence/growth',
      })
    }
  } else if (status === 'idle') {
    suggestions.push({
      id: 'first-run',
      title: 'ابدأ أول مهمة موحّدة',
      reason: 'مساحة العمل جاهزة — املأ النموذج على اليمين وشغّل التحليل مرة واحدة.',
      icon: Bot,
      tone: 'info',
    })
  }

  return suggestions.slice(0, 5)
}

export function SmartSuggestions({ items }: { items: SmartSuggestion[] }) {
  return (
    <Card
      title="اقتراحات ذكية"
      subtitle="مستنتجة من بياناتك الحالية فقط — بدون أي مزوّد خارجي"
      testId="workspace-smart-suggestions-card"
    >
      {items.length === 0 ? (
        <EmptyState
          icon={TrendingUp}
          title="لا توجد اقتراحات الآن"
          description="كل شيء يبدو جيدًا — لا توجد إشارات تشغيلية تستدعي إجراءً فوريًا."
          testId="workspace-smart-suggestions-empty"
        />
      ) : (
        <ul className="suggestion-list" data-testid="workspace-smart-suggestions-list">
          {items.map((suggestion) => {
            const Icon = suggestion.icon
            const content = (
              <>
                <span className={`suggestion-list__icon suggestion-list__icon--${suggestion.tone}`} aria-hidden>
                  <Icon size={18} strokeWidth={1.7} />
                </span>
                <div className="suggestion-list__text">
                  <strong data-testid={`workspace-suggestion-title-${suggestion.id}`}>{suggestion.title}</strong>
                  <small data-testid={`workspace-suggestion-reason-${suggestion.id}`}>{suggestion.reason}</small>
                </div>
                {suggestion.path ? (
                  <span className="suggestion-list__chevron" aria-hidden>
                    <ChevronLeft size={16} className="rtl-flip" />
                  </span>
                ) : null}
              </>
            )
            return (
              <li key={suggestion.id} data-testid={`workspace-suggestion-${suggestion.id}`}>
                {suggestion.path ? (
                  <NavLink to={suggestion.path} className="suggestion-list__item">
                    {content}
                  </NavLink>
                ) : (
                  <div className="suggestion-list__item">{content}</div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

/* ────────────────────────────────────────────────────────────── */
/*  Utilities                                                     */
/* ────────────────────────────────────────────────────────────── */

function formatTimeAgo(iso: string): string {
  try {
    const then = new Date(iso).getTime()
    const now = Date.now()
    const diff = Math.max(0, now - then)
    const minutes = Math.floor(diff / 60000)
    if (minutes < 1) return 'قبل لحظات'
    if (minutes < 60) return `قبل ${minutes} دقيقة`
    const hours = Math.floor(minutes / 60)
    if (hours < 24) return `قبل ${hours} ساعة`
    const days = Math.floor(hours / 24)
    return `قبل ${days} يوم`
  } catch {
    return '—'
  }
}
