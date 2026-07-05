import { Bot, Lightbulb, Rocket, SearchCheck, Sparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { QuickActionPanel } from '../components/ui/QuickActionPanel'
import { SectionHeader } from '../components/ui/SectionHeader'
import { SkeletonBlock } from '../components/ui/SkeletonBlock'
import { usePlatformSummary } from '../context/platform-context'

type WorkspaceResult = {
  growth_decision?: string
  confidence_score?: number
  module?: string
  growth_summary?: string
  unified_next_actions?: string[]
  business_process?: { process_id: string; run_id: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }
}

export default function AIWorkspacePage() {
  const { refresh, processOverview, knowledgeOverview } = usePlatformSummary() as any
  const [objective, setObjective] = useState('نريد توصية تشغيلية موحدة لإطلاق عرض موجه لقطاع المطاعم')
  const [sector, setSector] = useState('المطاعم والكافيهات')
  const [customerDescription, setCustomerDescription] = useState('مطعم جديد يريد هوية واضحة وتغليف ولوحات وقوائم لزيادة المبيعات')
  const [result, setResult] = useState<WorkspaceResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const suggestedActions = useMemo(
    () => [
      { title: 'تشغيل خطة نمو موحدة', description: 'ابدأ بأكثر مسار استخدامًا لبناء قرار سريع.', path: '/recommendations', icon: Rocket, testId: 'workspace-primary-action-growth' },
      { title: 'تحليل عميل جديد', description: 'إذا كان لديك عميل أو فرصة جديدة فابدأ من هنا.', path: '/customer-intelligence', icon: SearchCheck, testId: 'workspace-primary-action-customer' },
      { title: 'مراجعة المعرفة', description: 'تحقق من التكرارات أو الفجوات قبل تشغيل عمليات جديدة.', path: '/knowledge', icon: Lightbulb, testId: 'workspace-primary-action-knowledge' },
    ],
    [],
  )

  const recentProcess = processOverview?.processes?.find((item: any) => item.last_run)
  const knowledgeSummary = knowledgeOverview?.summary ?? {}

  const handleRun = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<WorkspaceResult>('/growth/execute', {
        objective,
        customer_description: customerDescription,
        sector,
        business_size: 'متوسط',
        needs: ['هوية بصرية', 'تغليف', 'لوحات', 'قوائم طعام'],
        business_context: 'نستهدف افتتاح مشروع جديد وبناء ظهور قوي',
        current_offer: 'باقة مطاعم متكاملة',
        constraints: ['ميزانية محدودة', 'منافسة سعرية'],
        focus_area: 'generate',
      })
      setResult(response)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تشغيل المهمة.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="ai-workspace-page">
      <section className="page-hero" data-testid="ai-workspace-hero">
        <div>
          <p className="eyebrow">AI Workspace</p>
          <h2 className="page-title">ابدأ من هنا وشغّل أهم العمليات بأقل عدد من الخطوات</h2>
          <p className="page-description">مساحة العمل أصبحت نقطة البداية الرئيسية للمنصة: إدخال المهمة، اختيار أسرع إجراء، ومتابعة آخر نتيجة من نفس المكان.</p>
        </div>
        <div className="hero-status" data-testid="workspace-hero-status">
          <StatusPill label="آخر عملية" value={recentProcess?.name ?? 'لا توجد تشغيلات بعد'} testId="workspace-hero-last-process" />
          <StatusPill label="المعرفة" value={`${knowledgeSummary.total ?? 0} عنصر`} testId="workspace-hero-knowledge-count" />
        </div>
      </section>

      <QuickActionPanel items={suggestedActions} testId="workspace-primary-actions-panel" />

      <div className="content-grid content-grid--two" data-testid="ai-workspace-grid">
        <Card title="ابدأ مهمة جديدة" subtitle="أدخل أقل قدر من المعلومات ثم شغّل المسار الموحد" testId="ai-workspace-form-card">
          <SectionHeader
            eyebrow="الخطوة 1"
            title="ما الذي تريد إنجازه الآن؟"
            description="اكتب الهدف والقطاع ووصفًا سريعًا للعميل، ثم دع مساحة العمل توجهك للنتيجة التالية."
            testId="workspace-form-header"
          />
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
            <Button onClick={handleRun} disabled={loading} data-testid="workspace-run-button">{loading ? 'جارٍ التشغيل...' : 'شغّل المهمة الآن'}</Button>
          </div>
          {error ? <p className="error-text" data-testid="workspace-error-text">{error}</p> : null}
        </Card>

        <Card title="آخر نتيجة" subtitle="ملخص تنفيذي سريع من نفس مساحة العمل" testId="ai-workspace-result-card">
          {loading ? (
            <div className="skeleton-stack" data-testid="workspace-result-loading">
              <SkeletonBlock className="skeleton-block--lg" testId="workspace-loading-1" />
              <SkeletonBlock testId="workspace-loading-2" />
              <SkeletonBlock testId="workspace-loading-3" />
            </div>
          ) : result ? (
            <div className="metric-list">
              <div data-testid="workspace-result-type"><span>النوع</span><strong>{result.module ?? 'growth'}</strong></div>
              <div data-testid="workspace-result-decision"><span>القرار</span><strong>{result.growth_decision ?? '—'}</strong></div>
              <div data-testid="workspace-result-confidence"><span>الثقة</span><strong>{result.confidence_score ?? 0}</strong></div>
              <div data-testid="workspace-result-summary"><span>الملخص</span><strong>{result.growth_summary ?? 'لا يوجد ملخص بعد'}</strong></div>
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

        {result?.unified_next_actions?.length ? (
          <Card title="الخطوات التالية" subtitle="إجراءات مقترحة مباشرة بعد تشغيل المهمة" testId="workspace-growth-actions-card">
            <div className="pill-list" data-testid="workspace-growth-actions-list">
              {result.unified_next_actions.map((item, index) => (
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