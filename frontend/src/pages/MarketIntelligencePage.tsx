import { useRef, useState } from 'react'
import { Sparkles, LineChart } from 'lucide-react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { ConfidenceValue } from '../components/ui/ConfidenceValue'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState } from '../components/ui/EmptyState'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { ResultSkeleton } from '../components/ui/ResultSkeleton'
import { StatusBadge } from '../components/ui/StatusBadge'
import { formatProcessState, processStateTone } from '../lib/labels'
import { usePlatformSummary } from '../context/platform-context'
import { useToast } from '../lib/toast'

type MarketResponse = {
  analysis_type: string
  recommended_decision: string
  confidence_score: number
  opportunities: string[]
  threats: string[]
  pricing_recommendations: string[]
  business_process?: { process_id: string; run_id: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }
}

export default function MarketIntelligencePage() {
  const { refresh } = usePlatformSummary()
  const toast = useToast()
  const resultRef = useRef<HTMLDivElement | null>(null)
  const [form, setForm] = useState({
    objective: 'نريد تحليل السوق لقطاع المطاعم والكافيهات واتخاذ قرار نمو',
    sector: 'المطاعم والكافيهات',
    focus_area: 'market',
    business_context: 'التوسع بخدمات الهوية والتغليف واللوحات',
    current_offer: 'باقة مطاعم متكاملة',
    constraints: 'ميزانية محدودة, منافسة سعرية',
  })
  const [result, setResult] = useState<MarketResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const runAnalysis = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<MarketResponse>('/market/analyze', {
        objective: form.objective,
        sector: form.sector,
        focus_area: form.focus_area,
        business_context: form.business_context,
        current_offer: form.current_offer,
        constraints: form.constraints.split(',').map((item) => item.trim()).filter(Boolean),
      })
      setResult(response)
      toast.success('اكتمل تحليل السوق')
      await refresh()
      window.requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    } catch (err) {
      const message = err instanceof Error ? err.message : 'تعذر تنفيذ تحليل السوق.'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="market-intelligence-page">
      <section className="page-hero section-lead" data-testid="market-hero">
        <div>
          <p className="eyebrow">ذكاء السوق</p>
          <h2 className="page-title">اقرأ السوق قبل أي توسّع</h2>
          <p className="page-description">أدخل هدفك والسياق ثم شغّل التحليل — القرار والفرص والتهديدات ستظهر أسفل النموذج.</p>
        </div>
        <div className="section-lead__actions">
          <Button icon={Sparkles} loading={loading} onClick={runAnalysis} data-testid="market-run-analysis-button-hero">
            {loading ? 'جارٍ التحليل...' : 'حلّل السوق الآن'}
          </Button>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="market-error-text">{error}</p> : null}
      <div className="content-grid content-grid--two">
        <Card title="سؤال السوق" subtitle="الحقول المطلوبة لتشغيل التحليل" testId="market-query-card">
          <div className="form-grid">
            <FieldGroup label="الهدف" testId="market-objective-field"><TextArea rows={4} value={form.objective} onChange={(event) => setForm({ ...form, objective: event.target.value })} testId="market-objective-input" /></FieldGroup>
            <FieldGroup label="القطاع" testId="market-sector-field"><TextInput value={form.sector} onChange={(event) => setForm({ ...form, sector: event.target.value })} testId="market-sector-input" /></FieldGroup>
            <FieldGroup label="السياق التجاري" testId="market-context-field"><TextArea rows={3} value={form.business_context} onChange={(event) => setForm({ ...form, business_context: event.target.value })} testId="market-context-input" /></FieldGroup>
            <FieldGroup label="العرض الحالي" testId="market-offer-field"><TextInput value={form.current_offer} onChange={(event) => setForm({ ...form, current_offer: event.target.value })} testId="market-offer-input" /></FieldGroup>
          </div>
          <div className="button-row"><Button icon={Sparkles} loading={loading} onClick={runAnalysis} data-testid="market-run-analysis-button">{loading ? 'جارٍ التحليل...' : 'حلّل السوق'}</Button></div>
        </Card>
        <div ref={resultRef}>
          <Card title="ملخص القرار" subtitle="النتيجة السوقية الحالية" testId="market-decision-card">
            {loading && !result ? (
              <ResultSkeleton testId="market-result-loading" />
            ) : result ? (
              <div className="metric-list">
                <div data-testid="market-analysis-type"><span>نوع التحليل</span><strong>{result.analysis_type}</strong></div>
                <div data-testid="market-decision"><span>القرار</span><strong>{result.recommended_decision}</strong></div>
                <div data-testid="market-confidence"><span>الثقة</span><ConfidenceValue value={result.confidence_score} /></div>
                <div data-testid="market-process-state"><span>حالة العملية</span><StatusBadge label={formatProcessState(result.business_process?.state)} tone={processStateTone(result.business_process?.state)} testId="market-process-state-badge" /></div>
              </div>
            ) : (
              <EmptyState
                icon={LineChart}
                title="لم يبدأ التحليل بعد"
                description="اضغط «حلّل السوق» لتظهر التوصية والفرص والتهديدات هنا."
                testId="market-empty-state"
              />
            )}
          </Card>
        </div>
      </div>
      {result ? (
        <Card title="الفرص والتهديدات" subtitle="المخرجات القابلة للتنفيذ" testId="market-opportunities-table-card">
          <DataTable
            testId="market-opportunities-table"
            rows={result.opportunities.map((opportunity, index) => ({ opportunity, threat: result.threats[index] ?? '—', pricing: result.pricing_recommendations[index] ?? '—' }))}
            columns={[
              { key: 'opportunity', label: 'الفرصة', render: (row) => row.opportunity },
              { key: 'threat', label: 'التهديد', render: (row) => row.threat },
              { key: 'pricing', label: 'التسعير', render: (row) => row.pricing },
            ]}
          />
        </Card>
      ) : null}
    </div>
  )
}
