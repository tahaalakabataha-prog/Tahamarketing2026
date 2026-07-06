import { Activity, Cpu, Database, ListChecks } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { usePlatformSummary } from '../context/platform-context'
import { Card } from '../components/ui/Card'
import { StatCard } from '../components/ui/StatCard'
import { StatusBadge } from '../components/ui/StatusBadge'
import { uiTerminology } from '../lib/ui-terminology'
import { formatProcessState, processStateTone } from '../lib/labels'

export default function SettingsPage() {
  const { health, providers, catalog, knowledgeOverview, processOverview } = usePlatformSummary()
  const activeProviders = providers.filter((p) => p.enabled).length
  const defaultProvider = providers.find((p) => p.default_provider)
  const totalKnowledge = knowledgeOverview?.summary?.total ?? 0
  const duplicateKnowledge = knowledgeOverview?.summary?.duplicates ?? 0
  const completed = processOverview?.status_counts?.completed ?? 0
  const failed = processOverview?.status_counts?.failed ?? 0
  const engines = catalog?.engines.length ?? 0

  const healthy = health?.status === 'ok'

  return (
    <div className="page-stack" data-testid="settings-page">
      <section className="page-hero section-lead" data-testid="settings-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.overview}</p>
          <h2 className="page-title">نظرة عامة على النظام</h2>
          <p className="page-description">صحة الخلفية · المزودات · المعرفة · العمليات — في مكان واحد.</p>
        </div>
        <div className="hero-status" data-testid="settings-health-status">
          <StatusBadge
            label={healthy ? 'النظام جاهز' : 'يحتاج تحقق'}
            tone={healthy ? 'active' : 'pending'}
            testId="settings-system-status-badge"
          />
        </div>
      </section>

      <section className="stats-grid" data-testid="settings-stats-grid">
        <StatCard icon={Activity} label="جاهزية الخلفية" value={healthy ? 'يعمل' : (health?.status ?? '—')} tone="accent" testId="settings-stat-health" />
        <StatCard icon={Cpu} label="مزودات مفعّلة" value={`${activeProviders} / ${providers.length}`} testId="settings-stat-providers" />
        <StatCard icon={Database} label="عناصر المعرفة" value={totalKnowledge} testId="settings-stat-knowledge" />
        <StatCard icon={ListChecks} label="عمليات مكتملة" value={completed} testId="settings-stat-processes" />
      </section>

      <div className="content-grid content-grid--two">
        <Card title="النظام والمزودات" subtitle="ملخص إدارة الذكاء الحالي" testId="settings-system-card">
          <div className="metric-list">
            <div data-testid="settings-system-service"><span>الخدمة</span><strong>{health?.service ?? '—'}</strong></div>
            <div data-testid="settings-providers-default"><span>المزود الافتراضي</span><strong>{defaultProvider?.name ?? 'غير محدد'}</strong></div>
            <div data-testid="settings-providers-total"><span>إجمالي المزودات</span><strong>{providers.length}</strong></div>
            <div data-testid="settings-engines"><span>محركات المعرفة</span><strong>{engines}</strong></div>
          </div>
          <div className="button-row">
            <NavLink to="/control-center/ai-providers" className="ui-button ui-button--secondary ui-button--sm" data-testid="settings-open-providers">
              افتح إدارة المزودات
            </NavLink>
          </div>
        </Card>

        <Card title="المعرفة والعمليات" subtitle="حالة قاعدة المعرفة وسجل التشغيل" testId="settings-knowledge-card">
          <div className="metric-list">
            <div data-testid="settings-knowledge-total"><span>إجمالي عناصر المعرفة</span><strong>{totalKnowledge}</strong></div>
            <div data-testid="settings-knowledge-duplicates"><span>تكرارات</span><strong>{duplicateKnowledge}</strong></div>
            <div data-testid="settings-processes-completed"><span>عمليات مكتملة</span><strong>{completed}</strong></div>
            <div data-testid="settings-processes-failed"><span>عمليات متعثّرة</span><StatusBadge label={formatProcessState(failed > 0 ? 'failed' : 'completed')} tone={processStateTone(failed > 0 ? 'failed' : 'completed')} testId="settings-processes-failed-badge" /></div>
          </div>
          <div className="button-row">
            <NavLink to="/operations/knowledge" className="ui-button ui-button--secondary ui-button--sm" data-testid="settings-open-knowledge">
              افتح إدارة المعرفة
            </NavLink>
          </div>
        </Card>
      </div>
    </div>
  )
}
