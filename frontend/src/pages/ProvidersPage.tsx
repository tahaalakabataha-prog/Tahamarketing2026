import { useEffect, useState } from 'react'
import { api } from '../lib/api'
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
      setError(err instanceof Error ? err.message : 'تعذر تحميل المزودات.')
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
          <p className="eyebrow">AI Providers</p>
          <h2 className="page-title">إدارة المزودات الحالية من الـ Backend</h2>
        </div>
        <Button variant="secondary" onClick={fetchProviders} data-testid="providers-refresh-button">{loading ? 'Refreshing...' : 'Refresh Providers'}</Button>
      </section>
      {error ? <p className="error-text" data-testid="providers-error-text">{error}</p> : null}
      <Card title="Providers Table" subtitle="مرتبطة بـ API المزودات الحالية" testId="providers-table-card">
        <DataTable
          testId="providers-table"
          rows={providers}
          columns={[
            { key: 'name', label: 'Provider', render: (row) => row.name },
            { key: 'type', label: 'Type', render: (row) => row.type },
            { key: 'capabilities', label: 'Capabilities', render: (row) => row.supported_capabilities.join(', ') || '—' },
            { key: 'priority', label: 'Priority', render: (row) => row.priority },
            { key: 'status', label: 'Status', render: (row) => <StatusBadge label={row.status} tone={row.enabled ? 'active' : 'pending'} testId={`provider-status-${row.provider_id}`} /> },
            { key: 'default', label: 'Default', render: (row) => row.default_provider ? 'Yes' : 'No' },
          ]}
        />
      </Card>
    </div>
  )
}
