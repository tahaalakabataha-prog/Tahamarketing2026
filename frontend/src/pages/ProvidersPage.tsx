import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { uiTerminology } from '../lib/ui-terminology'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { StatusBadge } from '../components/ui/StatusBadge'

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
  const [providers, setProviders] = useState<Provider[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const fetchProviders = async () => {
    try {
      setLoading(true)
      setError('')
      const response = await api.get<Provider[]>('/ai/providers')
      setProviders(response)
    } catch (err) {
      setError(err instanceof Error ? err.message : uiTerminology.messages.loadProvidersFailed)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void fetchProviders()
  }, [])

  return (
    <div className="page-stack" data-testid="providers-page">
      <section className="page-hero" data-testid="providers-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.aiProviders}</p>
          <h2 className="page-title">أدر مزودي الذكاء من داخل مركز التحكم</h2>
          <p className="page-description">تم نقل مزودي الذكاء إلى مركز التحكم حتى تبقى إدارة النظام في مكان واحد بدل التوزيع على صفحات منفصلة.</p>
        </div>
        <Button variant="secondary" onClick={fetchProviders} data-testid="providers-refresh-button">{loading ? `${uiTerminology.common.loading}` : 'تحديث القائمة'}</Button>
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
