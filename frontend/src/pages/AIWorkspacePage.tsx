import { useState } from 'react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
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
  const { refresh } = usePlatformSummary()
  const [objective, setObjective] = useState('نريد توصية تشغيلية موحدة لإطلاق عرض موجه لقطاع المطاعم')
  const [sector, setSector] = useState('المطاعم والكافيهات')
  const [customerDescription, setCustomerDescription] = useState('مطعم جديد يريد هوية واضحة وتغليف ولوحات وقوائم لزيادة المبيعات')
  const [result, setResult] = useState<WorkspaceResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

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
          <h2 className="page-title">مساحة تشغيل موحدة للمهام الذكية</h2>
          <p className="page-description">واجهة تشغيل سريعة تستخدم Growth Workflow كنقطة تنفيذ موحدة للنمو والمبيعات.</p>
        </div>
      </section>

      <div className="content-grid content-grid--two" data-testid="ai-workspace-grid">
        <Card title="Run Workspace Task" subtitle="أدخل سياق المهمة ثم شغّلها" testId="ai-workspace-form-card">
          <div className="form-grid">
            <FieldGroup label="Objective" testId="workspace-objective-field">
              <TextArea value={objective} onChange={(event) => setObjective(event.target.value)} rows={4} testId="workspace-objective-input" />
            </FieldGroup>
            <FieldGroup label="Sector" testId="workspace-sector-field">
              <TextInput value={sector} onChange={(event) => setSector(event.target.value)} testId="workspace-sector-input" />
            </FieldGroup>
            <FieldGroup label="Customer Description" testId="workspace-customer-description-field">
              <TextArea value={customerDescription} onChange={(event) => setCustomerDescription(event.target.value)} rows={5} testId="workspace-customer-description-input" />
            </FieldGroup>
          </div>
          <div className="button-row">
            <Button onClick={handleRun} disabled={loading} data-testid="workspace-run-button">{loading ? 'Running...' : 'Run Intelligence Task'}</Button>
          </div>
          {error ? <p className="error-text" data-testid="workspace-error-text">{error}</p> : null}
        </Card>

        <Card title="Latest Result" subtitle="ملخص القرار الحالي" testId="ai-workspace-result-card">
          {result ? (
            <div className="metric-list">
              <div data-testid="workspace-result-type"><span>Type</span><strong>{result.module ?? 'growth'}</strong></div>
              <div data-testid="workspace-result-decision"><span>Decision</span><strong>{result.growth_decision ?? '—'}</strong></div>
              <div data-testid="workspace-result-confidence"><span>Confidence</span><strong>{result.confidence_score ?? 0}</strong></div>
              <div data-testid="workspace-result-summary"><span>Summary</span><strong>{result.growth_summary ?? 'No summary yet'}</strong></div>
              <div data-testid="workspace-result-process-state"><span>Process State</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : (
            <p className="empty-copy" data-testid="workspace-empty-state">شغّل مهمة من النموذج لعرض النتيجة هنا.</p>
          )}
        </Card>

        {result?.unified_next_actions?.length ? (
          <Card title="Growth Next Actions" subtitle="خطوات تنفيذية موحدة من الـ Growth Workflow" testId="workspace-growth-actions-card">
            <div className="pill-list" data-testid="workspace-growth-actions-list">
              {result.unified_next_actions.map((item, index) => (
                <span key={`${item}-${index}`} className="data-pill" data-testid={`workspace-growth-action-${index}`}>{item}</span>
              ))}
            </div>
          </Card>
        ) : null}
      </div>
    </div>
  )
}