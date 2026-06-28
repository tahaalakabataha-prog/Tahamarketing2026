import { usePlatformSummary } from '../context/platform-context'
import { Card } from '../components/ui/Card'

export default function SettingsPage() {
  const { health, providers, catalog } = usePlatformSummary()
  return (
    <div className="page-stack" data-testid="settings-page">
      <section className="page-hero" data-testid="settings-hero"><div><p className="eyebrow">Settings</p><h2 className="page-title">إعدادات المنصة والاعتمادات العامة</h2></div></section>
      <div className="content-grid content-grid--three">
        <Card title="System" subtitle="وضع الخلفية الحالي" testId="settings-system-card"><div className="metric-list"><div data-testid="settings-system-health"><span>Health</span><strong>{health?.status ?? 'Unknown'}</strong></div><div data-testid="settings-system-service"><span>Service</span><strong>{health?.service ?? '—'}</strong></div></div></Card>
        <Card title="Providers" subtitle="ملخص سريع" testId="settings-providers-card"><div className="metric-list"><div data-testid="settings-providers-total"><span>Total</span><strong>{providers.length}</strong></div><div data-testid="settings-providers-default"><span>Default</span><strong>{providers.find((item) => item.default_provider)?.name ?? '—'}</strong></div></div></Card>
        <Card title="Knowledge" subtitle="فهرسة المنصة" testId="settings-knowledge-card"><div className="metric-list"><div data-testid="settings-knowledge-files"><span>Files</span><strong>{catalog?.knowledge_files.length ?? 0}</strong></div><div data-testid="settings-knowledge-engines"><span>Engines</span><strong>{catalog?.engines.length ?? 0}</strong></div></div></Card>
      </div>
    </div>
  )
}