import { Activity, BrainCircuit, Cpu, Database } from 'lucide-react'
import { usePlatformSummary } from '../context/platform-context'
import { Card } from '../components/ui/Card'
import { StatCard } from '../components/ui/StatCard'
import { StatusBadge } from '../components/ui/StatusBadge'

export default function DashboardPage() {
  const { loading, error, health, providers, catalog } = usePlatformSummary()
  const activeProviders = providers.filter((provider) => provider.enabled).length
  const engines = catalog?.engines ?? []

  return (
    <div className="page-stack" data-testid="dashboard-page">
      <section className="page-hero" data-testid="dashboard-hero">
        <div>
          <p className="eyebrow">Platform Overview</p>
          <h2 className="page-title" data-testid="dashboard-title">منصة ذكاء تسويقي جاهزة للتشغيل والتوسع</h2>
          <p className="page-description" data-testid="dashboard-description">
            هذه الواجهة تعرض حالة المحرك الخلفي، القدرات المفهرسة، ومزودات الذكاء الحالية ضمن Shell احترافي موحد.
          </p>
        </div>
        <div className="hero-status" data-testid="dashboard-health-status">
          <StatusBadge label={health?.status === 'ok' ? 'System Live' : 'Pending'} tone={health?.status === 'ok' ? 'active' : 'pending'} testId="dashboard-system-status-badge" />
          <span>{loading ? 'Loading system snapshot...' : health?.service ?? 'No service data'}</span>
        </div>
      </section>

      <section className="stats-grid" data-testid="dashboard-stats-grid">
        <StatCard icon={Activity} label="Backend Health" value={health?.status ?? 'Unknown'} tone="accent" testId="dashboard-stat-health" />
        <StatCard icon={Cpu} label="AI Providers" value={providers.length} testId="dashboard-stat-providers" />
        <StatCard icon={BrainCircuit} label="Knowledge Engines" value={engines.length} testId="dashboard-stat-engines" />
        <StatCard icon={Database} label="Knowledge Files" value={catalog?.knowledge_files.length ?? 0} testId="dashboard-stat-knowledge-files" />
      </section>

      <section className="content-grid content-grid--dashboard" data-testid="dashboard-content-grid">
        <Card title="System Snapshot" subtitle="مؤشرات مباشرة من الـ APIs الحالية" testId="dashboard-system-snapshot-card">
          {error ? <p className="error-text" data-testid="dashboard-error-text">{error}</p> : null}
          <div className="metric-list">
            <div data-testid="dashboard-metric-active-providers"><span>مزودات مفعلة</span><strong>{activeProviders}</strong></div>
            <div data-testid="dashboard-metric-default-provider"><span>المزود الافتراضي</span><strong>{providers.find((item) => item.default_provider)?.provider_id ?? 'غير محدد'}</strong></div>
            <div data-testid="dashboard-metric-engines"><span>المحركات المسجلة</span><strong>{engines.map((item) => item.engine_id).slice(0, 4).join(' · ') || 'لا توجد بيانات'}</strong></div>
          </div>
        </Card>

        <Card title="Route Readiness" subtitle="الصفحات القابلة للعرض والربط" testId="dashboard-routes-card">
          <div className="route-readiness-list">
            {[
              ['Customer Intelligence', 'API Live'],
              ['Market Intelligence', 'API Live'],
              ['Recommendations', 'API Live'],
              ['AI Providers', 'API Live'],
              ['Business Processes', 'Mock + Shared Context'],
            ].map(([label, status], index) => (
              <div key={label} className="route-readiness-item" data-testid={`dashboard-route-readiness-${index}`}>
                <span>{label}</span>
                <StatusBadge label={status} tone={status.includes('Live') ? 'active' : 'pending'} testId={`dashboard-route-readiness-badge-${index}`} />
              </div>
            ))}
          </div>
        </Card>
      </section>
    </div>
  )
}