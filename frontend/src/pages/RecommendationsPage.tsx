import { useState } from 'react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { usePlatformSummary } from '../context/platform-context'

type RecommendationResponse = {
  recommendation_type: string
  recommended_decision: string
  recommended_services: string[]
  recommended_campaign: string[]
  recommended_pricing_strategy: string[]
  recommended_communication_style: string[]
  recommended_next_actions: string[]
  priority_score: number
  confidence_score: number
  business_process?: { process_id: string; run_id: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }
}

const basePayload = {
  objective: 'نريد توصية تشغيلية موحدة لإطلاق عرض موجه لقطاع المطاعم',
  customer_description: 'مطعم جديد يريد هوية واضحة وتغليف ولوحات وقوائم لزيادة المبيعات',
  sector: 'المطاعم والكافيهات',
  business_size: 'متوسط',
  needs: ['هوية بصرية', 'تغليف', 'لوحات', 'قوائم طعام'],
  business_context: 'نستهدف افتتاح مشروع جديد وبناء ظهور قوي',
  current_offer: 'باقة مطاعم متكاملة',
  constraints: ['ميزانية محدودة', 'منافسة سعرية'],
  focus_area: 'generate',
}

export default function RecommendationsPage() {
  const { refresh } = usePlatformSummary()
  const [result, setResult] = useState<RecommendationResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const runRecommendations = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<RecommendationResponse>('/recommendations/generate', basePayload)
      setResult(response)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر توليد التوصيات.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="recommendations-page">
      <section className="page-hero" data-testid="recommendations-hero">
        <div>
          <p className="eyebrow">Recommendations</p>
          <h2 className="page-title">توصيات موحدة فوق العميل والسوق والمعرفة</h2>
          <p className="page-description">هذه الصفحة تستخدم API التوصيات الفعلية لعرض قرار تشغيلي متكامل.</p>
        </div>
        <Button onClick={runRecommendations} disabled={loading} data-testid="recommendations-run-button">
          {loading ? 'Generating...' : 'Generate Recommendations'}
        </Button>
      </section>
      {error ? <p className="error-text" data-testid="recommendations-error-text">{error}</p> : null}

      <div className="content-grid content-grid--two">
        <Card title="Recommendation Snapshot" subtitle="مخرجات API التوصيات" testId="recommendations-snapshot-card">
          {result ? (
            <div className="metric-list">
              <div data-testid="recommendations-type"><span>Type</span><strong>{result.recommendation_type}</strong></div>
              <div data-testid="recommendations-decision"><span>Decision</span><strong>{result.recommended_decision}</strong></div>
              <div data-testid="recommendations-priority"><span>Priority</span><strong>{result.priority_score}</strong></div>
              <div data-testid="recommendations-confidence"><span>Confidence</span><strong>{result.confidence_score}</strong></div>
              <div data-testid="recommendations-process-state"><span>Process State</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : <p className="empty-copy" data-testid="recommendations-empty-state">شغّل التوصيات لعرض الملخص.</p>}
        </Card>

        <Card title="Communication & Campaign" subtitle="لغة التنفيذ والحملة المقترحة" testId="recommendations-campaign-card">
          {result ? (
            <div className="pill-list" data-testid="recommendations-campaign-list">
              {[...result.recommended_campaign, ...result.recommended_communication_style].map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`recommendations-campaign-pill-${index}`}>{item}</span>
              ))}
            </div>
          ) : <p className="empty-copy">لا توجد بيانات بعد.</p>}
        </Card>
      </div>

      {result ? (
        <Card title="Recommendation Matrix" subtitle="الخدمة + التسعير + الخطوة التالية" testId="recommendations-matrix-card">
          <DataTable
            testId="recommendations-matrix-table"
            rows={result.recommended_services.map((service, index) => ({
              service,
              pricing: result.recommended_pricing_strategy[index] ?? '—',
              nextAction: result.recommended_next_actions[index] ?? '—',
            }))}
            columns={[
              { key: 'service', label: 'Recommended Service', render: (row) => row.service },
              { key: 'pricing', label: 'Pricing Strategy', render: (row) => row.pricing },
              { key: 'nextAction', label: 'Next Action', render: (row) => row.nextAction },
            ]}
          />
        </Card>
      ) : null}
    </div>
  )
}
