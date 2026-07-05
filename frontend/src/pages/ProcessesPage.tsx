import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { StatusBadge } from '../components/ui/StatusBadge'
import { usePlatformSummary } from '../context/platform-context'

type ProcessStepSnapshot = { capability_id: string; service_plugin_key: string; operation: string; order: number; status: string }
type ProcessRunRecord = { run_id: string; state: string; updated_at: string; completed_capabilities: string[]; failed_capabilities: string[]; steps: ProcessStepSnapshot[] }
type ProcessState = { process_id: string; name: string; description: string; execution_sequence: string[]; current_state: string; last_run: ProcessRunRecord | null }

export default function ProcessesPage() {
  const { loading, error, processOverview } = usePlatformSummary()
  const processes: ProcessState[] = processOverview?.processes ?? []

  const toTone = (state: string) => {
    if (state === 'completed') return 'active' as const
    if (state === 'failed') return 'error' as const
    return 'pending' as const
  }

  return (
    <div className="page-stack" data-testid="processes-page">
      <section className="page-hero" data-testid="processes-hero">
        <div>
          <p className="eyebrow">إجراءات العمل</p>
          <h2 className="page-title">تابع العمليات الفعلية دون الحاجة لقراءة البنية الداخلية</h2>
          <p className="page-description">تم إبقاء جميع العمليات الحالية متاحة، لكن ضمن قسم تشغيلي واضح يوضح الحالة والمسار والخطوات المنفذة.</p>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="processes-error-text">{error}</p> : null}
      <Card title="سجل العمليات" subtitle="من نفس مصدر الحقيقة المستخدم في الخلفية" testId="processes-table-card">
        <DataTable
          testId="processes-table"
          rows={processes}
          columns={[
            { key: 'process', label: 'العملية', render: (row) => row.name },
            { key: 'state', label: 'الحالة', render: (row) => <StatusBadge label={loading ? 'جارٍ التحميل' : row.current_state} tone={toTone(row.current_state)} testId={`process-state-${row.process_id}`} /> },
            { key: 'capabilities', label: 'التسلسل', render: (row) => row.execution_sequence.join(' → ') || '—' },
            { key: 'lastRun', label: 'آخر تشغيل', render: (row) => row.last_run?.updated_at ? new Date(row.last_run.updated_at).toLocaleString() : 'لا يوجد تشغيل بعد' },
            { key: 'stepStatus', label: 'الخطوات', render: (row) => row.last_run?.steps.map((step) => `${step.capability_id}: ${step.status}`).join(' | ') || 'قيد الانتظار' },
          ]}
        />
      </Card>
    </div>
  )
}
