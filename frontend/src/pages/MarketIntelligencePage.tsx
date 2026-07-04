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
      <section className="page-hero"><div><p className="eyebrow">Market Intelligence</p><h2 className="page-title">قراءة السوق والفرص من داخل المنصة</h2></div></section>
      {error ? <p className="error-text" data-testid="market-error-text">{error}</p> : null}
      <div className="content-grid content-grid--two">
        <Card title="Market Query" subtitle="موصول بـ API تحليل السوق" testId="market-query-card">
          <div className="form-grid">
            <FieldGroup label="Objective" testId="market-objective-field"><TextArea rows={4} value={form.objective} onChange={(event) => setForm({ ...form, objective: event.target.value })} testId="market-objective-input" /></FieldGroup>
            <FieldGroup label="Sector" testId="market-sector-field"><TextInput value={form.sector} onChange={(event) => setForm({ ...form, sector: event.target.value })} testId="market-sector-input" /></FieldGroup>
            <FieldGroup label="Business Context" testId="market-context-field"><TextArea rows={3} value={form.business_context} onChange={(event) => setForm({ ...form, business_context: event.target.value })} testId="market-context-input" /></FieldGroup>
            <FieldGroup label="Current Offer" testId="market-offer-field"><TextInput value={form.current_offer} onChange={(event) => setForm({ ...form, current_offer: event.target.value })} testId="market-offer-input" /></FieldGroup>
          </div>
          <div className="button-row"><Button onClick={runAnalysis} disabled={loading} data-testid="market-run-analysis-button">{loading ? 'Running...' : 'Analyze Market'}</Button></div>
        </Card>
        <Card title="Decision Snapshot" subtitle="القرار السوقي الحالي" testId="market-decision-card">
          {result ? (
            <div className="metric-list">
              <div data-testid="market-analysis-type"><span>Type</span><strong>{result.analysis_type}</strong></div>
              <div data-testid="market-decision"><span>Decision</span><strong>{result.recommended_decision}</strong></div>
              <div data-testid="market-confidence"><span>Confidence</span><strong>{result.confidence_score}</strong></div>
              <div data-testid="market-process-state"><span>Process State</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : <p className="empty-copy" data-testid="market-empty-state">شغّل التحليل لعرض القرار.</p>}
        </Card>
      </div>
      {result ? (
        <Card title="Opportunities & Threats" subtitle="مخرجات السوق القابلة للقراءة" testId="market-opportunities-table-card">
          <DataTable
            testId="market-opportunities-table"
            rows={result.opportunities.map((opportunity, index) => ({ opportunity, threat: result.threats[index] ?? '—', pricing: result.pricing_recommendations[index] ?? '—' }))}
            columns={[
              { key: 'opportunity', label: 'Opportunity', render: (row) => row.opportunity },
              { key: 'threat', label: 'Threat', render: (row) => row.threat },
              { key: 'pricing', label: 'Pricing', render: (row) => row.pricing },
            ]}
          />
        </Card>
      ) : null}
    </div>
  )
}