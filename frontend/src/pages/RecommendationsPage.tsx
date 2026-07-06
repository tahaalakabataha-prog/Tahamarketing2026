import { useRef, useState } from 'react'
import { Rocket, TrendingUp } from 'lucide-react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { ConfidenceValue } from '../components/ui/ConfidenceValue'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState } from '../components/ui/EmptyState'
import { ResultSkeleton } from '../components/ui/ResultSkeleton'
import { StatusBadge } from '../components/ui/StatusBadge'
import { formatProcessState, processStateTone } from '../lib/labels'
import { usePlatformSummary } from '../context/platform-context'
import { useToast } from '../lib/toast'

type RecommendationResponse = {
  module: string
  growth_decision: string
  growth_summary: string
  north_star_goal: string
  unified_next_actions: string[]
  priority_score: number
  confidence_score: number
  sales: { value_proposition: string[]; sales_playbook: string[]; pipeline_actions: string[] }
  campaign: { campaign_angles: string[]; channel_plan: string[]; launch_sequence: string[] }
  content: { messaging_pillars: string[]; hook_library: string[]; content_plan: string[] }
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
  const toast = useToast()
  const resultRef = useRef<HTMLDivElement | null>(null)
  const [result, setResult] = useState<RecommendationResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const runRecommendations = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<RecommendationResponse>('/growth/execute', basePayload)
      setResult(response)
      toast.success('تم توليد خطة النمو')
      await refresh()
      window.requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    } catch (err) {
      const message = err instanceof Error ? err.message : 'تعذر توليد التوصيات.'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="recommendations-page">
      <section className="page-hero section-lead" data-testid="recommendations-hero">
        <div>
          <p className="eyebrow">النمو والتوصيات</p>
          <h2 className="page-title">حوّل التحليل إلى خطة نمو قابلة للتنفيذ</h2>
          <p className="page-description">تشغيل واحد يولّد قرار النمو + مسار المبيعات + الحملة + المحتوى في جدول واحد.</p>
        </div>
        <div className="section-lead__actions">
          <Button icon={Rocket} loading={loading} onClick={runRecommendations} data-testid="recommendations-run-button">
            {loading ? 'جارٍ التوليد...' : 'أنشئ خطة النمو'}
          </Button>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="recommendations-error-text">{error}</p> : null}

      <div className="content-grid content-grid--two">
        <div ref={resultRef}>
          <Card title="ملخص الخطة" subtitle="أهم المخرجات التنفيذية في لقطة واحدة" testId="recommendations-snapshot-card">
            {loading && !result ? (
              <ResultSkeleton testId="recommendations-result-loading" />
            ) : result ? (
              <div className="metric-list">
                <div data-testid="recommendations-type"><span>الوحدة</span><strong>{result.module}</strong></div>
                <div data-testid="recommendations-decision"><span>القرار</span><strong>{result.growth_decision}</strong></div>
                <div data-testid="recommendations-priority"><span>الأولوية</span><strong>{result.priority_score}</strong></div>
                <div data-testid="recommendations-confidence"><span>الثقة</span><ConfidenceValue value={result.confidence_score} /></div>
                <div data-testid="recommendations-process-state"><span>حالة العملية</span><StatusBadge label={formatProcessState(result.business_process?.state)} tone={processStateTone(result.business_process?.state)} testId="recommendations-process-state-badge" /></div>
              </div>
            ) : (
              <EmptyState
                icon={TrendingUp}
                title="لم تُنشأ خطة بعد"
                description="اضغط «أنشئ خطة النمو» ليظهر القرار والأولوية والثقة هنا."
                testId="recommendations-empty-state"
              />
            )}
          </Card>
        </div>

        <Card title="الحملة والرسائل" subtitle="لغة التنفيذ والتواصل المقترحة" testId="recommendations-campaign-card">
          {result ? (
            <div className="pill-list" data-testid="recommendations-campaign-list">
              {[...result.campaign.campaign_angles, ...result.content.messaging_pillars].map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`recommendations-campaign-pill-${index}`}>{item}</span>
              ))}
            </div>
          ) : (
            <EmptyState
              icon={Rocket}
              title="لا توجد زوايا حملة بعد"
              description="ستظهر زوايا الحملة وركائز الرسائل هنا بعد تشغيل الخطة."
              testId="recommendations-campaign-empty"
            />
          )}
        </Card>
      </div>

      {result ? (
        <Card title="مصفوفة التنفيذ" subtitle="مبيعات · حملة · محتوى · الخطوة التالية" testId="recommendations-matrix-card">
          <DataTable
            testId="recommendations-matrix-table"
            rows={result.sales.sales_playbook.map((service, index) => ({
              service,
              campaign: result.campaign.launch_sequence[index] ?? '—',
              content: result.content.content_plan[index] ?? '—',
              nextAction: result.unified_next_actions[index] ?? '—',
            }))}
            columns={[
              { key: 'service', label: 'المسار البيعي', render: (row) => row.service },
              { key: 'campaign', label: 'خطوة الحملة', render: (row) => row.campaign },
              { key: 'content', label: 'خطة المحتوى', render: (row) => row.content },
              { key: 'nextAction', label: 'الخطوة التالية', render: (row) => row.nextAction },
            ]}
          />
        </Card>
      ) : null}
    </div>
  )
}
