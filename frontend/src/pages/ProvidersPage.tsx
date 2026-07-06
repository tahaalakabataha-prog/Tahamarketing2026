import { useEffect, useState } from 'react'
import { Cpu, RefreshCw } from 'lucide-react'
import { api } from '../lib/api'
import { uiTerminology } from '../lib/ui-terminology'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { EmptyState } from '../components/ui/EmptyState'
import { SkeletonBlock } from '../components/ui/SkeletonBlock'
import { StatusBadge } from '../components/ui/StatusBadge'
import { useToast } from '../lib/toast'

type Provider = {
  provider_id: string
  name: string
  type: string
  supported_capabilities: string[]
  priority: number
  enabled: boolean
  default_provider: boolean
  status: string
}

export default function ProvidersPage() {
  const toast = useToast()
  const [providers, setProviders] = useState<Provider[]>([])
  const [loading, setLoading] = useState(false)
  const [initialLoaded, setInitialLoaded] = useState(false)
  const [error, setError] = useState('')

  const fetchProviders = async (announce = false) => {
    try {
      setLoading(true)
      setError('')
      const response = await api.get<Provider[]>('/ai/providers')
      setProviders(response)
      if (announce) toast.success('تم تحديث قائمة المزودات')
    } catch (err) {
      const message = err instanceof Error ? err.message : uiTerminology.messages.loadProvidersFailed
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
      setInitialLoaded(true)
    }
  }

  useEffect(() => {
    void fetchProviders(false)
  }, [])

  return (
    <div className="page-stack" data-testid="providers-page">
      <section className="page-hero section-lead" data-testid="providers-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.aiProviders}</p>
          <h2 className="page-title">مزودو الذكاء</h2>
          <p className="page-description">القائمة الحية للمزودات، القدرات المدعومة، والأولوية.</p>
        </div>
        <div className="section-lead__actions">
          <Button icon={RefreshCw} variant="secondary" loading={loading} onClick={() => fetchProviders(true)} data-testid="providers-refresh-button">
            {loading ? uiTerminology.common.loading : 'حدّث القائمة'}
          </Button>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="providers-error-text">{error}</p> : null}
      <Card title="سجل المزودات" subtitle="مرتبط مباشرة بـ API المزودات الحالية" testId="providers-table-card">
        {loading && !initialLoaded ? (
          <div className="skeleton-stack" data-testid="providers-loading">
            <SkeletonBlock testId="providers-loading-1" />
            <SkeletonBlock testId="providers-loading-2" />
            <SkeletonBlock testId="providers-loading-3" />
          </div>
        ) : providers.length === 0 ? (
          <EmptyState
            icon={Cpu}
            title="لا توجد مزودات مسجلة"
            description="سجّل مزوّد ذكاء واحدًا على الأقل لتفعيل قدرات المسار الموحّد."
            testId="providers-empty-state"
          />
        ) : (
          <DataTable
            testId="providers-table"
            rows={providers}
            columns={[
              { key: 'name', label: 'المزود', render: (row) => row.name },
              { key: 'type', label: 'النوع', render: (row) => row.type },
              { key: 'capabilities', label: 'القدرات', render: (row) => row.supported_capabilities.join(' · ') || '—' },
              { key: 'priority', label: 'الأولوية', render: (row) => row.priority },
              { key: 'status', label: 'الحالة', render: (row) => <StatusBadge label={row.enabled ? 'مفعّل' : 'معطّل'} tone={row.enabled ? 'active' : 'muted'} testId={`provider-status-${row.provider_id}`} /> },
              { key: 'default', label: 'الافتراضي', render: (row) => row.default_provider ? 'نعم' : '—' },
            ]}
          />
        )}
      </Card>
    </div>
  )
}
