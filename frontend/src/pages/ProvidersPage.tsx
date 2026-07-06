import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../lib/api'
import { uiTerminology } from '../lib/ui-terminology'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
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
          <h2 className="page-title">مزودو الذكاء الحاليون</h2>
          <p className="page-description">القائمة الحية للمزودات المفعّلة والقدرات المدعومة والأولوية.</p>
        </div>
        <div className="section-lead__actions">
          <Button icon={RefreshCw} variant="secondary" loading={loading} onClick={() => fetchProviders(true)} data-testid="providers-refresh-button">
            {loading ? uiTerminology.common.loading : 'تحديث القائمة'}
          </Button>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="providers-error-text">{error}</p> : null}
      <Card title="سجل المزودات" subtitle="مرتبط مباشرة بـ API المزودات الحالية" testId="providers-table-card">
        <DataTable
          testId="providers-table"
          rows={providers}
          columns={[
            { key: 'name', label: 'المزود', render: (row) => row.name },
            { key: 'type', label: 'النوع', render: (row) => row.type },
            { key: 'capabilities', label: 'القدرات', render: (row) => row.supported_capabilities.join(', ') || '—' },
            { key: 'priority', label: 'الأولوية', render: (row) => row.priority },
            { key: 'status', label: 'الحالة', render: (row) => <StatusBadge label={row.status} tone={row.enabled ? 'active' : 'pending'} testId={`provider-status-${row.provider_id}`} /> },
            { key: 'default', label: 'الافتراضي', render: (row) => row.default_provider ? 'نعم' : 'لا' },
          ]}
        />
      </Card>
    </div>
  )
}
