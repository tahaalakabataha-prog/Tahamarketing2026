import { useState } from 'react'
import { api } from '../lib/api'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { usePlatformSummary } from '../context/platform-context'

type CustomerResponse = {
  customer_segment: string
  confidence_score: number
  recommended_services: string[]
  cross_sell: string[]
  risk_level: string
  customer_action_plan: string[]
  business_process?: { process_id: string; run_id: string; name: string; state: string; completed_capabilities: string[]; failed_capabilities: string[]; execution_sequence: string[] }
}

export default function CustomerIntelligencePage() {
  const { refresh } = usePlatformSummary()
  const [form, setForm] = useState({
    customer_description: 'شركة ناشئة تحتاج هوية بصرية ومطبوعات ولوحات لتحسين ظهورها',
    sector: 'الشركات',
    business_size: 'صغير',
    needs: 'هوية بصرية, مطبوعات تجارية, لوحات إعلانية',
  })
  const [result, setResult] = useState<CustomerResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const runAnalysis = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.post<CustomerResponse>('/customer/analyze', {
        customer_description: form.customer_description,
        sector: form.sector,
        business_size: form.business_size,
        needs: form.needs.split(',').map((item) => item.trim()).filter(Boolean),
      })
      setResult(response)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تنفيذ تحليل العميل.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack" data-testid="customer-intelligence-page">
      <section className="page-hero"><div><p className="eyebrow">ذكاء العملاء</p><h2 className="page-title">افهم العميل أولًا قبل اتخاذ أي قرار</h2><p className="page-description">هذا القسم يجمع تحليل العميل والخدمات المناسبة والخطوات التالية ضمن رحلة واضحة لفريق التسويق.</p></div></section>
      <div className="content-grid content-grid--two">
        <Card title="بيانات العميل" subtitle="مدخلات التحليل المرتبطة مباشرة بمحرك الذكاء" testId="customer-form-card">
          <div className="form-grid">
            <FieldGroup label="وصف العميل" testId="customer-description-field"><TextArea rows={4} value={form.customer_description} onChange={(event) => setForm({ ...form, customer_description: event.target.value })} testId="customer-description-input" /></FieldGroup>
            <FieldGroup label="القطاع" testId="customer-sector-field"><TextInput value={form.sector} onChange={(event) => setForm({ ...form, sector: event.target.value })} testId="customer-sector-input" /></FieldGroup>
            <FieldGroup label="حجم النشاط" testId="customer-size-field"><TextInput value={form.business_size} onChange={(event) => setForm({ ...form, business_size: event.target.value })} testId="customer-size-input" /></FieldGroup>
            <FieldGroup label="الاحتياجات" testId="customer-needs-field"><TextArea rows={4} value={form.needs} onChange={(event) => setForm({ ...form, needs: event.target.value })} testId="customer-needs-input" /></FieldGroup>
          </div>
          <div className="button-row"><Button onClick={runAnalysis} disabled={loading} data-testid="customer-run-analysis-button">{loading ? 'جارٍ التحليل...' : 'حلّل العميل'}</Button></div>
          {error ? <p className="error-text" data-testid="customer-error-text">{error}</p> : null}
        </Card>
        <Card title="ملخص العميل" subtitle="مخرجات فعلية تدعم اتخاذ القرار" testId="customer-output-card">
          {result ? (
            <div className="metric-list">
              <div data-testid="customer-output-segment"><span>الشريحة</span><strong>{result.customer_segment}</strong></div>
              <div data-testid="customer-output-risk"><span>المخاطر</span><strong>{result.risk_level}</strong></div>
              <div data-testid="customer-output-confidence"><span>الثقة</span><strong>{result.confidence_score}</strong></div>
              <div data-testid="customer-output-process-state"><span>حالة العملية</span><strong>{result.business_process?.state ?? 'idle'}</strong></div>
            </div>
          ) : <p className="empty-copy" data-testid="customer-empty-state">شغّل التحليل لعرض النتائج.</p>}
        </Card>
      </div>

      {result ? (
        <Card title="الخدمات المقترحة" subtitle="الخدمات الأساسية مع فرص البيع الإضافي" testId="customer-services-table-card">
          <DataTable
            testId="customer-services-table"
            rows={result.recommended_services.map((service, index) => ({ service, crossSell: result.cross_sell[index] ?? '—', nextAction: result.customer_action_plan[index] ?? '—' }))}
            columns={[
              { key: 'service', label: 'الخدمة', render: (row) => row.service },
              { key: 'crossSell', label: 'فرصة إضافية', render: (row) => row.crossSell },
              { key: 'nextAction', label: 'الخطوة التالية', render: (row) => row.nextAction },
            ]}
          />
        </Card>
      ) : null}
    </div>
  )
}