import { useState } from 'react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { usePlatformSummary } from '../context/platform-context'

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
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تنفيذ تحليل السوق.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="market-intelligence-page">
      <section className="page-hero"><div><p className="eyebrow">ذكاء السوق</p><h2 className="page-title">اقرأ السوق قبل التوسع أو إطلاق أي مبادرة</h2><p className="page-description">هذا القسم يجمع قراءة السوق والفرص والتهديدات والتسعير في تجربة واحدة مناسبة لاتخاذ القرار.</p></div></section>
      {error ? <p className="error-text" data-testid="market-error-text">{error}</p> : null}
      <div className="content-grid content-grid--two">
        <Card title="سؤال السوق" subtitle="صياغة واضحة للمطلوب قبل تشغيل التحليل" testId="market-query-card">
          <div className="form-grid">
            <FieldGroup label="الهدف" testId="market-objective-field"><TextArea rows={4} value={form.objective} onChange={(event) => setForm({ ...form, objective: event.target.value })} testId="market-objective-input" /></FieldGroup>
            <FieldGroup label="القطاع" testId="market-sector-field"><TextInput value={form.sector} onChange={(event) => setForm({ ...form, sector: event.target.value })} testId="market-sector-input" /></FieldGroup>
            <FieldGroup label="السياق التجاري" testId="market-context-field"><TextArea rows={3} value={form.business_context} onChange={(event) => setForm({ ...form, business_context: event.target.value })} testId="market-context-input" /></FieldGroup>
            <FieldGroup label="العرض الحالي" testId="market-offer-field"><TextInput value={form.current_offer} onChange={(event) => setForm({ ...form, current_offer: event.target.value })} testId="market-offer-input" /></FieldGroup>
          </div>
          <div className="button-row"><Button onClick={runAnalysis} disabled={loading} data-testid="market-run-analysis-button">{loading ? 'جارٍ التحليل...' : 'حلّل السوق'}</Button></div>
        </Card>
        <Card title="ملخص القرار" subtitle="النتيجة السوقية الحالية في صيغة قابلة للتنفيذ" testId="market-decision-card">
          {result ? (
            <div className="metric-list">
              <div data-testid="market-analysis-type"><span>نوع التحليل</span><strong>{result.analysis_type}</strong></div>
              <div data-testid="market-decision"><span>القرار</span><strong>{result.recommended_decision}</strong></div>
              <div data-testid="market-confidence"><span>الثقة</span><strong>{result.confidence_score}</strong></div>
              <div data-testid="market-process-state"><span>حالة العملية</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : <p className="empty-copy" data-testid="market-empty-state">شغّل التحليل لعرض القرار.</p>}
        </Card>
      </div>
      {result ? (
        <Card title="الفرص والتهديدات" subtitle="مخرجات السوق القابلة للقراءة واتخاذ القرار" testId="market-opportunities-table-card">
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