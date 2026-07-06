import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState } from '../components/ui/EmptyState'
import { SkeletonBlock } from '../components/ui/SkeletonBlock'
import { StatusBadge } from '../components/ui/StatusBadge'
import { formatProcessState, processStateTone } from '../lib/labels'
import { usePlatformSummary } from '../context/platform-context'
import { ListChecks } from 'lucide-react'

type ProcessStepSnapshot = { capability_id: string; service_plugin_key: string; operation: string; order: number; status: string }
type ProcessRunRecord = { run_id: string; state: string; updated_at: string; completed_capabilities: string[]; failed_capabilities: string[]; steps: ProcessStepSnapshot[] }
type ProcessState = { process_id: string; name: string; description: string; execution_sequence: string[]; current_state: string; last_run: ProcessRunRecord | null }

export default function ProcessesPage() {
  const { loading, error, processOverview } = usePlatformSummary()
  const processes: ProcessState[] = processOverview?.processes ?? []

  return (
    <div className="page-stack" data-testid="processes-page">
      <section className="page-hero section-lead" data-testid="processes-hero">
        <div>
          <p className="eyebrow">إجراءات العمل</p>
          <h2 className="page-title">تابع العمليات الفعلية داخل المنصة</h2>
          <p className="page-description">الحالة · التسلسل · وقت آخر تشغيل · الخطوات.</p>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="processes-error-text">{error}</p> : null}
      <Card title="سجل العمليات" subtitle="من نفس مصدر الحقيقة المستخدم في الخلفية" testId="processes-table-card">
        {loading && processes.length === 0 ? (
          <div className="skeleton-stack" data-testid="processes-loading">
            <SkeletonBlock testId="processes-loading-1" />
            <SkeletonBlock testId="processes-loading-2" />
            <SkeletonBlock testId="processes-loading-3" />
          </div>
        ) : processes.length === 0 ? (
          <EmptyState
            icon={ListChecks}
            title="لا توجد عمليات بعد"
            description="ابدأ من مساحة العمل لتظهر العمليات المنفّذة هنا."
            testId="processes-empty-state"
          />
        ) : (
          <DataTable
            testId="processes-table"
            rows={processes}
            columns={[
              { key: 'process', label: 'العملية', render: (row) => row.name },
              { key: 'state', label: 'الحالة', render: (row) => <StatusBadge label={formatProcessState(row.current_state)} tone={processStateTone(row.current_state)} testId={`process-state-${row.process_id}`} /> },
              { key: 'capabilities', label: 'التسلسل', render: (row) => row.execution_sequence.join(' → ') || '—' },
              { key: 'lastRun', label: 'آخر تشغيل', render: (row) => row.last_run?.updated_at ? new Date(row.last_run.updated_at).toLocaleString() : 'لم يبدأ بعد' },
              { key: 'stepStatus', label: 'الخطوات', render: (row) => row.last_run?.steps.map((step) => `${step.capability_id}: ${formatProcessState(step.status)}`).join(' | ') || 'بانتظار البدء' },
            ]}
          />
        )}
      </Card>
    </div>
  )
}
