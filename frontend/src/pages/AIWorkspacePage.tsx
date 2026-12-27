import { Bot, Lightbulb, PlayCircle, Rocket, SearchCheck } from 'lucide-react'
import { useMemo, useRef } from 'react'
import { api } from '../lib/api'
import { uiTerminology } from '../lib/ui-terminology'
import { formatIntent, formatProcessState, processStateTone } from '../lib/labels'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { ConfidenceValue } from '../components/ui/ConfidenceValue'
import { EmptyState } from '../components/ui/EmptyState'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { QuickActionPanel } from '../components/ui/QuickActionPanel'
import { ResultSkeleton } from '../components/ui/ResultSkeleton'
import { SectionHeader } from '../components/ui/SectionHeader'
import { StatusBadge } from '../components/ui/StatusBadge'
import { StatusPill } from '../components/ui/StatusPill'
import { usePlatformSummary } from '../context/platform-context'
import { useToast } from '../lib/toast'
import { useWorkspace } from '../lib/workspace-context'
import type { WorkspaceResult } from '../lib/workspace-context'
import {
  ExecutionStatusTimeline,
  ExecutiveSummary,
  PlatformSnapshot,
  ResumeCard,
  SmartSuggestions,
  deriveSuggestions,
} from '../components/workspace/WorkspaceIntelligence'

export default function AIWorkspacePage() {
  const { refresh, processOverview, knowledgeOverview, providers, health, loading: platformLoading } =
    usePlatformSummary()
  const workspace = useWorkspace()
  const toast = useToast()
  const resultRef = useRef<HTMLDivElement | null>(null)

  const { form, updateForm, lastResult, status, lastRunAt } = workspace
  const isBusy = status === 'analyzing' || status === 'executing'

  const suggestedActions = useMemo(
    () => [
      { title: 'شغّل خطة نمو موحدة', description: 'مسار واحد يجمع كل مخرجات النمو.', path: '/intelligence/growth', icon: Rocket, testId: 'workspace-primary-action-growth' },
      { title: 'حلّل عميلاً جديدًا', description: 'ابدأ من فهم العميل قبل أي قرار.', path: '/intelligence/customers', icon: SearchCheck, testId: 'workspace-primary-action-customer' },
      { title: 'راجع المعرفة', description: 'نظّف التكرارات قبل تشغيل مهام جديدة.', path: '/operations/knowledge', icon: Lightbulb, testId: 'workspace-primary-action-knowledge' },
    ],
    [],
  )

  const recentProcess = processOverview?.processes?.find((item) => item.last_run) ?? null
  const knowledgeSummary = knowledgeOverview?.summary ?? {}
  const activeProviders = providers.filter((item) => item.enabled).length
  const failedProcesses = processOverview?.status_counts?.failed ?? 0
  const completedProcesses = processOverview?.status_counts?.completed ?? 0

  // Resumable = latest process that still needs attention (running / failed)
  const resumable = useMemo(() => {
    if (!processOverview) return null
    const found = processOverview.processes.find(
      (p) => p.current_state === 'running' || p.current_state === 'failed',
    )
    return found ?? null
  }, [processOverview])

  const smartSuggestions = useMemo(
    () =>
      deriveSuggestions({
        activeProviders,
        duplicateKnowledge: knowledgeSummary.duplicates ?? 0,
        orphanKnowledge: knowledgeSummary.orphans ?? 0,
        failedProcesses,
        lastResult,
        status,
      }),
    [activeProviders, knowledgeSummary.duplicates, knowledgeSummary.orphans, failedProcesses, lastResult, status],
  )

  const handleRun = async () => {
    try {
      if (!form.objective.trim()) { toast.error('اكتب اسم المنتج أو الخدمة أولاً'); return }
      workspace.markRunStart()
      const response = await api.post<WorkspaceResult>('/workspace/unified-execute', {
        request_text: form.objective,
        customer_description: form.customer_description,
        sector: form.sector,
        business_size: '',
        needs: [],
        business_context: 'طه العقبة للطباعة والتصاميم في تعز، الحوبان. خدمات الطباعة والنقش بالليزر وUV والهدايا الدعائية. نركز على الشركات والمؤسسات وطلبات الكميات، إلى جانب الأفراد.',
        current_offer: '',
        constraints: [],
      })
      workspace.setLastResult(response)
      const avgConfidence = Math.round(
        ((response.analysis.confidence ?? 0) + (response.recommendations.confidence ?? 0)) / 2,
      )
      const finished =
        response.errors.length > 0
          ? 'failed'
          : avgConfidence < 60
            ? 'needs_review'
            : 'completed'
      workspace.markRunEnd(finished)
      toast.success('تم تشغيل المهمة الموحّدة')
      await refresh()
      window.requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    } catch (err) {
      const message = err instanceof Error ? err.message : uiTerminology.messages.runTaskFailed
      workspace.markRunEnd('failed')
      toast.error(message)
    }
  }

  return (
    <div className="page-stack" data-testid="ai-workspace-page">
      <section className="page-hero" data-testid="ai-workspace-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.workspace}</p>
          <h2 className="page-title">مساحة العمل — مساعدك التنفيذي</h2>
          <p className="page-description">اكتب طلبك مرة واحدة — التحليل والتوصية وخطة النمو تظهر في نفس الشاشة.</p>
        </div>
        <div className="hero-status" data-testid="workspace-hero-status">
          <StatusPill label="آخر عملية" value={recentProcess?.name ?? 'لا توجد تشغيلات بعد'} testId="workspace-hero-last-process" />
          <StatusPill label="المعرفة" value={`${knowledgeSummary.total ?? 0} عنصر`} testId="workspace-hero-knowledge-count" />
        </div>
      </section>

      <ExecutionStatusTimeline status={status} />

      <QuickActionPanel items={suggestedActions} testId="workspace-primary-actions-panel" />

      <ResumeCard resumable={resumable} lastResult={lastResult} />

      <PlatformSnapshot
        health={health}
        activeProviders={activeProviders}
        totalKnowledge={knowledgeSummary.total ?? 0}
        duplicateKnowledge={knowledgeSummary.duplicates ?? 0}
        completedProcesses={completedProcesses}
        failedProcesses={failedProcesses}
        lastProcessName={recentProcess?.name ?? null}
        loading={platformLoading}
      />

      <div className="content-grid content-grid--two" data-testid="ai-workspace-grid">
        <Card title="ابدأ مهمة جديدة" subtitle="اكتب المنتج أو الخدمة والهدف التسويقي، ثم شغّل التحليل" testId="ai-workspace-form-card">
          <SectionHeader eyebrow="الخطوة 1" title="ما المنتج أو الخدمة التي تريد تسويقها؟" description="اكتب الطلب مرة واحدة، وسيقوم المسار الموحّد بتحليله واختيار القدرات والعملية المناسبة تلقائيًا." testId="workspace-form-header" />
          <div className="form-grid">
            <FieldGroup label="الهدف" testId="workspace-objective-field">
              <TextArea value={form.objective} onChange={(event) => updateForm({ objective: event.target.value })} rows={4} testId="workspace-objective-input" />
            </FieldGroup>
            <FieldGroup label="القطاع" testId="workspace-sector-field">
              <TextInput value={form.sector} onChange={(event) => updateForm({ sector: event.target.value })} testId="workspace-sector-input" />
            </FieldGroup>
            <FieldGroup label="وصف العميل أو الحالة" testId="workspace-customer-description-field">
              <TextArea value={form.customer_description} onChange={(event) => updateForm({ customer_description: event.target.value })} rows={5} testId="workspace-customer-description-input" />
            </FieldGroup>
          </div>
          <div className="button-row">
            <Button icon={PlayCircle} loading={isBusy} onClick={handleRun} data-testid="workspace-run-button">{isBusy ? uiTerminology.common.running : 'شغّل المهمة'}</Button>
          </div>
          {status === 'failed' ? <p className="error-text" data-testid="workspace-error-text">تعذر تنفيذ المهمة — راجع الاقتراحات الذكية أو أعد المحاولة.</p> : null}
        </Card>

        <div ref={resultRef}>
          <ExecutiveSummary result={lastResult} status={status} lastRunAt={lastRunAt} />
        </div>
      </div>

      {lastResult?.marketing_draft ? (
        <Card title="مسودة الإعلان الجاهزة" subtitle="مسودة أولية للمراجعة، وليست نتيجة بحث سوقي" testId="workspace-marketing-draft-card">
          <div className="metric-list">
            <div><span>العميل المستهدف</span><strong>{lastResult.marketing_draft.audience}</strong></div>
            <div><span>المنتج</span><strong>{lastResult.marketing_draft.product}</strong></div>
            <div><span>عنوان الإعلان</span><strong>{lastResult.marketing_draft.title}</strong></div>
            <div><span>الشعار</span><strong>{lastResult.marketing_draft.slogan}</strong></div>
            <div><span>نص الإعلان</span><strong>{lastResult.marketing_draft.details}</strong></div>
            <div><span>قناة التسويق</span><strong>{lastResult.marketing_draft.channel}</strong></div>
            <div><span>فكرة التصميم</span><strong>{lastResult.marketing_draft.design}</strong></div>
            <div><span>رسالة المبيعات</span><strong>{lastResult.marketing_draft.sales_message}</strong></div>
            <div><span>الخطوة التالية</span><strong>{lastResult.marketing_draft.next_step}</strong></div>
          </div>
          <h3>أفكار الحملة الثلاث</h3>
          {lastResult.marketing_draft.ideas?.map(idea => <div key={idea.name}><strong>{idea.name}: {idea.headline}</strong><p>{idea.idea} — {idea.cta}</p></div>)}
          <h3>مراجعة قبل النشر</h3>
          {lastResult.marketing_draft.review?.checklist.map(item => <p key={item}>• {item}</p>)}
          <p>{lastResult.marketing_draft.notice}</p>
        </Card>
      ) : null}
      <SmartSuggestions items={smartSuggestions} />

      <div className="content-grid content-grid--two">
        <Card title="آخر النتيجة الموحّدة" subtitle="لقطة سريعة من آخر تشغيل ناجح" testId="ai-workspace-result-card">
          {isBusy ? (
            <ResultSkeleton testId="workspace-result-loading" />
          ) : lastResult ? (
            <div className="metric-list">
              <div data-testid="workspace-result-type"><span>النية الرئيسية</span><strong>{formatIntent(lastResult.pipeline.primary_intent ?? lastResult.pipeline.task_type)}</strong></div>
              <div data-testid="workspace-result-decision"><span>قرار التوصية</span><strong>{lastResult.recommendations.decision ?? '—'}</strong></div>
              <div data-testid="workspace-result-confidence"><span>ثقة التحليل</span><ConfidenceValue value={lastResult.analysis.confidence} /></div>
              <div data-testid="workspace-result-summary"><span>ملخص النمو</span><strong>{lastResult.growth_plan.summary ?? 'لا يوجد ملخص بعد'}</strong></div>
              <div data-testid="workspace-result-process-state"><span>حالة العملية</span><StatusBadge label={formatProcessState(lastResult.business_process?.state)} tone={processStateTone(lastResult.business_process?.state)} testId="workspace-result-process-state-badge" /></div>
            </div>
          ) : (
            <EmptyState
              icon={Bot}
              title="لا توجد نتيجة بعد"
              description="ابدأ أول مهمة من النموذج أو استخدم أحد الإجراءات السريعة ليظهر الملخص التنفيذي هنا مباشرة."
              testId="workspace-empty-state"
            />
          )}
        </Card>

        {lastResult?.next_steps?.length ? (
          <Card title="الخطوات التالية" subtitle="إجراءات موحدة بعد تنفيذ الطلب" testId="workspace-growth-actions-card">
            <div className="pill-list" data-testid="workspace-growth-actions-list">
              {lastResult.next_steps.map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`workspace-growth-action-${index}`}>{item}</span>
              ))}
            </div>
          </Card>
        ) : (
          <Card title="الإجراءات المقترحة" subtitle="ما الذي يمكنك فعله الآن قبل تشغيل أي مهمة؟" testId="workspace-suggested-actions-card">
            <div className="pill-list" data-testid="workspace-suggested-actions-list">
              {['راجع أحدث توصية', 'تحقق من ملخص المعرفة', 'ابدأ بتحليل عميل جديد'].map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`workspace-suggested-action-${index}`}>{item}</span>
              ))}
            </div>
          </Card>
        )}
      </div>

      {lastResult ? (
        <div className="content-grid content-grid--two">
          <Card title="التحليل" subtitle="تحليل العميل والسوق في نفس المساحة" testId="workspace-analysis-card">
            <div className="metric-list">
              <div data-testid="workspace-analysis-customer"><span>تحليل العميل</span><strong>{lastResult.analysis.customer_summary}</strong></div>
              <div data-testid="workspace-analysis-market"><span>تحليل السوق</span><strong>{lastResult.analysis.market_summary}</strong></div>
              <div data-testid="workspace-analysis-task-type"><span>نوع المهمة</span><strong>{formatIntent(lastResult.pipeline.task_type)}</strong></div>
            </div>
          </Card>

          <Card title="التوصيات" subtitle="قرار موحد مع الخدمات والحملة والتسعير" testId="workspace-recommendations-card">
            <div className="pill-list" data-testid="workspace-recommendations-pills">
              {[...lastResult.recommendations.services, ...lastResult.recommendations.campaign, ...lastResult.recommendations.pricing].slice(0, 8).map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`workspace-recommendation-pill-${index}`}>{item}</span>
              ))}
            </div>
          </Card>

          <Card title="خطة النمو" subtitle="مخرجات مسار النمو داخل مساحة العمل نفسها" testId="workspace-growth-plan-card">
            <div className="metric-list">
              <div data-testid="workspace-growth-plan-decision"><span>قرار النمو</span><strong>{lastResult.growth_plan.decision}</strong></div>
              <div data-testid="workspace-growth-plan-sales"><span>المبيعات</span><strong>{lastResult.growth_plan.sales.sales_summary ?? '—'}</strong></div>
              <div data-testid="workspace-growth-plan-campaign"><span>الحملة</span><strong>{lastResult.growth_plan.campaign.campaign_summary ?? '—'}</strong></div>
              <div data-testid="workspace-growth-plan-content"><span>المحتوى</span><strong>{lastResult.growth_plan.content.content_summary ?? '—'}</strong></div>
            </div>
          </Card>

          <Card title="العمليات المنفذة" subtitle="ما الذي شغّله المسار الموحّد فعليًا؟" testId="workspace-executed-processes-card">
            <div className="route-readiness-list">
              {lastResult.executed_processes.map((item, index) => (
                <div key={`${item.process_id}-${index}`} className="route-readiness-item" data-testid={`workspace-executed-process-${index}`}>
                  <div>
                    <span>{item.name}</span>
                    <small>{item.execution_sequence.join(' → ')}</small>
                  </div>
                  <StatusBadge label={formatProcessState(item.state)} tone={processStateTone(item.state)} testId={`workspace-executed-process-badge-${index}`} />
                </div>
              ))}
            </div>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
