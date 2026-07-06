import { Bot, Lightbulb, PlayCircle, Rocket, SearchCheck } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { api } from '../lib/api'
import { uiTerminology } from '../lib/ui-terminology'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { QuickActionPanel } from '../components/ui/QuickActionPanel'
import { SectionHeader } from '../components/ui/SectionHeader'
import { SkeletonBlock } from '../components/ui/SkeletonBlock'
import { usePlatformSummary } from '../context/platform-context'
import { useToast } from '../lib/toast'

type WorkspaceResult = {
  request_text: string
  normalized_request: Record<string, unknown>
  pipeline: { stages: string[]; selected_services: string[]; executed_services: string[]; primary_intent?: string; task_type?: string; reasoning?: string[] }
  analysis: { customer_summary: string; market_summary: string; confidence: number }
  recommendations: { decision: string; services: string[]; campaign: string[]; pricing: string[]; next_actions: string[]; confidence: number }
  growth_plan: {
    summary: string
    decision: string
    sales: { sales_summary?: string; sales_playbook?: string[]; pipeline_actions?: string[] }
    campaign: { campaign_summary?: string; campaign_angles?: string[]; launch_sequence?: string[] }
    content: { content_summary?: string; messaging_pillars?: string[]; content_plan?: string[] }
    confidence: number
  }
  next_steps: string[]
  executed_processes: Array<{ process_id: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }>
  service_results: Record<string, unknown>
  business_process?: { process_id: string; run_id?: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }
  errors: Array<{ service_key: string; error_type: string; message: string }>
}

export default function AIWorkspacePage() {
  const { refresh, processOverview, knowledgeOverview } = usePlatformSummary() as any
  const toast = useToast()
  const resultRef = useRef<HTMLDivElement | null>(null)
  const [objective, setObjective] = useState('نريد توصية تشغيلية موحدة لإطلاق عرض موجه لقطاع المطاعم')
  const [sector, setSector] = useState('المطاعم والكافيهات')
  const [customerDescription, setCustomerDescription] = useState('مطعم جديد يريد هوية واضحة وتغليف ولوحات وقوائم لزيادة المبيعات')
  const [result, setResult] = useState<WorkspaceResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const suggestedActions = useMemo(
    () => [
      { title: 'تشغيل خطة نمو موحدة', description: 'ابدأ بأكثر مسار استخدامًا لبناء قرار سريع.', path: '/intelligence/growth', icon: Rocket, testId: 'workspace-primary-action-growth' },
      { title: 'تحليل عميل جديد', description: 'إذا كان لديك عميل أو فرصة جديدة فابدأ من هنا.', path: '/intelligence/customers', icon: SearchCheck, testId: 'workspace-primary-action-customer' },
      { title: 'مراجعة المعرفة', description: 'تحقق من التكرارات أو الفجوات قبل تشغيل عمليات جديدة.', path: '/operations/knowledge', icon: Lightbulb, testId: 'workspace-primary-action-knowledge' },
    ],
    [],
  )

  const recentProcess = processOverview?.processes?.find((item: any) => item.last_run)
  const knowledgeSummary = knowledgeOverview?.summary ?? {}

  const handleRun = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<WorkspaceResult>('/workspace/unified-execute', {
        request_text: objective,
        customer_description: customerDescription,
        sector,
        business_size: 'متوسط',
        needs: ['هوية بصرية', 'تغليف', 'لوحات', 'قوائم طعام'],
        business_context: 'نستهدف افتتاح مشروع جديد وبناء ظهور قوي',
        current_offer: 'باقة مطاعم متكاملة',
        constraints: ['ميزانية محدودة', 'منافسة سعرية'],
      })
      setResult(response)
      toast.success('تم تشغيل المهمة الموحّدة')
      await refresh()
      window.requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    } catch (err) {
      const message = err instanceof Error ? err.message : uiTerminology.messages.runTaskFailed
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="ai-workspace-page">
      <section className="page-hero" data-testid="ai-workspace-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.workspace}</p>
          <h2 className="page-title">ابدأ من هنا وشغّل أهم العمليات بأقل عدد من الخطوات</h2>
          <p className="page-description">اكتب الطلب مرة واحدة — تحصل على تحليل + توصية + خطة نمو + عملية منفّذة داخل نفس المساحة.</p>
        </div>
        <div className="hero-status" data-testid="workspace-hero-status">
          <StatusPill label="آخر عملية" value={recentProcess?.name ?? 'لا توجد تشغيلات بعد'} testId="workspace-hero-last-process" />
          <StatusPill label="المعرفة" value={`${knowledgeSummary.total ?? 0} عنصر`} testId="workspace-hero-knowledge-count" />
        </div>
      </section>

      <QuickActionPanel items={suggestedActions} testId="workspace-primary-actions-panel" />

      <div className="content-grid content-grid--two" data-testid="ai-workspace-grid">
        <Card title="ابدأ مهمة جديدة" subtitle="أدخل أقل قدر من المعلومات ثم شغّل المسار الموحد" testId="ai-workspace-form-card">
          <SectionHeader eyebrow="الخطوة 1" title="ما الطلب الذي تريد تشغيله الآن؟" description="اكتب الطلب مرة واحدة، وسيقوم المسار الموحّد بتحليله واختيار القدرات والعملية المناسبة تلقائيًا." testId="workspace-form-header" />
          <div className="form-grid">
            <FieldGroup label="الهدف" testId="workspace-objective-field">
              <TextArea value={objective} onChange={(event) => setObjective(event.target.value)} rows={4} testId="workspace-objective-input" />
            </FieldGroup>
            <FieldGroup label="القطاع" testId="workspace-sector-field">
              <TextInput value={sector} onChange={(event) => setSector(event.target.value)} testId="workspace-sector-input" />
            </FieldGroup>
            <FieldGroup label="وصف العميل أو الحالة" testId="workspace-customer-description-field">
              <TextArea value={customerDescription} onChange={(event) => setCustomerDescription(event.target.value)} rows={5} testId="workspace-customer-description-input" />
            </FieldGroup>
          </div>
          <div className="button-row">
            <Button icon={PlayCircle} loading={loading} onClick={handleRun} data-testid="workspace-run-button">{loading ? uiTerminology.common.running : 'شغّل المهمة الآن'}</Button>
          </div>
          {error ? <p className="error-text" data-testid="workspace-error-text">{error}</p> : null}
        </Card>

        <div ref={resultRef}>
        <Card title="الطلب الموحد" subtitle="النتيجة المجمعة من جميع القدرات المناسبة" testId="ai-workspace-result-card">
          {loading ? (
            <div className="skeleton-stack" data-testid="workspace-result-loading">
              <SkeletonBlock className="skeleton-block--lg" testId="workspace-loading-1" />
              <SkeletonBlock testId="workspace-loading-2" />
              <SkeletonBlock testId="workspace-loading-3" />
            </div>
          ) : result ? (
            <div className="metric-list">
              <div data-testid="workspace-result-type"><span>النية الرئيسية</span><strong>{result.pipeline.primary_intent ?? '—'}</strong></div>
              <div data-testid="workspace-result-decision"><span>قرار التوصية</span><strong>{result.recommendations.decision ?? '—'}</strong></div>
              <div data-testid="workspace-result-confidence"><span>ثقة التحليل</span><strong>{result.analysis.confidence ?? 0}</strong></div>
              <div data-testid="workspace-result-summary"><span>ملخص النمو</span><strong>{result.growth_plan.summary ?? 'لا يوجد ملخص بعد'}</strong></div>
              <div data-testid="workspace-result-process-state"><span>حالة العملية</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : (
            <EmptyState
              icon={Bot}
              title="لا توجد نتيجة بعد"
              description="ابدأ أول مهمة من النموذج أو استخدم أحد الإجراءات السريعة ليظهر الملخص التنفيذي هنا مباشرة."
              actionLabel="املأ النموذج"
              onAction={() => document.getElementById('root')?.scrollTo?.({ top: 0, behavior: 'smooth' })}
              testId="workspace-empty-state"
            />
          )}
        </Card>
        </div>

        {result?.next_steps?.length ? (
          <Card title="الخطوات التالية" subtitle="إجراءات موحدة بعد تنفيذ الطلب" testId="workspace-growth-actions-card">
            <div className="pill-list" data-testid="workspace-growth-actions-list">
              {result.next_steps.map((item, index) => (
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

        {result ? (
          <>
            <Card title="التحليل" subtitle="تحليل العميل والسوق في نفس المساحة" testId="workspace-analysis-card">
              <div className="metric-list">
                <div data-testid="workspace-analysis-customer"><span>تحليل العميل</span><strong>{result.analysis.customer_summary}</strong></div>
                <div data-testid="workspace-analysis-market"><span>تحليل السوق</span><strong>{result.analysis.market_summary}</strong></div>
                <div data-testid="workspace-analysis-task-type"><span>نوع المهمة</span><strong>{result.pipeline.task_type ?? '—'}</strong></div>
              </div>
            </Card>

            <Card title="التوصيات" subtitle="قرار موحد مع الخدمات والحملة والتسعير" testId="workspace-recommendations-card">
              <div className="pill-list" data-testid="workspace-recommendations-pills">
                {[...result.recommendations.services, ...result.recommendations.campaign, ...result.recommendations.pricing].slice(0, 8).map((item, index) => (
                  <span key={`${item}-${index}`} className="data-pill" data-testid={`workspace-recommendation-pill-${index}`}>{item}</span>
                ))}
              </div>
            </Card>

            <Card title="خطة النمو" subtitle="مخرجات مسار النمو داخل مساحة العمل نفسها" testId="workspace-growth-plan-card">
              <div className="metric-list">
                <div data-testid="workspace-growth-plan-decision"><span>قرار النمو</span><strong>{result.growth_plan.decision}</strong></div>
                <div data-testid="workspace-growth-plan-sales"><span>المبيعات</span><strong>{result.growth_plan.sales.sales_summary ?? '—'}</strong></div>
                <div data-testid="workspace-growth-plan-campaign"><span>الحملة</span><strong>{result.growth_plan.campaign.campaign_summary ?? '—'}</strong></div>
                <div data-testid="workspace-growth-plan-content"><span>المحتوى</span><strong>{result.growth_plan.content.content_summary ?? '—'}</strong></div>
              </div>
            </Card>

            <Card title="العمليات المنفذة" subtitle="ما الذي شغّله المسار الموحّد فعليًا؟" testId="workspace-executed-processes-card">
              <div className="route-readiness-list">
                {result.executed_processes.map((item, index) => (
                  <div key={`${item.process_id}-${index}`} className="route-readiness-item" data-testid={`workspace-executed-process-${index}`}>
                    <div>
                      <span>{item.name}</span>
                      <small>{item.execution_sequence.join(' → ')}</small>
                    </div>
                    <strong>{item.state}</strong>
                  </div>
                ))}
              </div>
            </Card>
          </>
        ) : null}
      </div>
    </div>
  )
}

function StatusPill({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="status-pill" data-testid={testId}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}