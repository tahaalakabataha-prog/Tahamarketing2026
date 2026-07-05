import { Activity, ArrowLeft, BrainCircuit, Cpu, Database, FileText, Lightbulb, PlayCircle } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { usePlatformSummary } from '../context/platform-context'
import { uiTerminology } from '../lib/ui-terminology'
import { Card } from '../components/ui/Card'
import { EmptyState } from '../components/ui/EmptyState'
import { QuickActionPanel } from '../components/ui/QuickActionPanel'
import { SectionHeader } from '../components/ui/SectionHeader'
import { SkeletonBlock } from '../components/ui/SkeletonBlock'
import { StatCard } from '../components/ui/StatCard'
import { StatusBadge } from '../components/ui/StatusBadge'

export default function DashboardPage() {
  const { loading, error, health, providers, catalog, processOverview, knowledgeOverview } = usePlatformSummary() as any
  const activeProviders = providers.filter((provider: any) => provider.enabled).length
  const engines = catalog?.engines ?? []
  const processes = processOverview?.processes ?? []
  const completedProcesses = processOverview?.status_counts.completed ?? 0
  const failedProcesses = processOverview?.status_counts.failed ?? 0
  const recentProcesses = processes.filter((item: any) => item.last_run).slice(0, 3)
  const recentRecommendationProcess = processes.find((item: any) => item.process_id === 'growth_workflow_process' || item.process_id === 'recommendation_process')
  const knowledgeSummary = knowledgeOverview?.summary ?? {}
  const actionItems = [
    { title: 'ابدأ من مساحة العمل', description: 'أسرع نقطة دخول لتقليل عدد الخطوات والوصول للنتيجة.', path: '/', icon: PlayCircle, testId: 'dashboard-action-workspace' },
    { title: 'راجع آخر توصية', description: recentRecommendationProcess?.last_run ? 'توجد توصية حديثة يمكنك البناء عليها.' : 'لا توجد توصية حديثة، شغّل خطة جديدة.', path: '/intelligence/growth', icon: Lightbulb, testId: 'dashboard-action-recommendation' },
    { title: 'نظّف المعرفة عند الحاجة', description: `${knowledgeSummary.duplicates ?? 0} تكرارات و${knowledgeSummary.orphans ?? 0} عناصر غير مرتبطة تحتاج مراجعة.`, path: '/operations/knowledge', icon: FileText, testId: 'dashboard-action-knowledge' },
  ]

  return (
    <div className="page-stack" data-testid="dashboard-page">
      <section className="page-hero" data-testid="dashboard-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.dashboard}</p>
          <h2 className="page-title" data-testid="dashboard-title">ماذا تفعل الآن؟ هذا هو ملخص المنصة التنفيذي</h2>
          <p className="page-description" data-testid="dashboard-description">
            الداشبورد لم يعد شاشة عرض فقط؛ بل يوجّهك للخطوة التالية عبر الإجراءات المقترحة، آخر العمليات، حالة النظام، وملخص المعرفة.
          </p>
        </div>
        <div className="hero-status" data-testid="dashboard-health-status">
          <StatusBadge label={health?.status === 'ok' ? 'النظام جاهز' : 'قيد التحقق'} tone={health?.status === 'ok' ? 'active' : 'pending'} testId="dashboard-system-status-badge" />
          <span>{loading ? 'جارٍ تحميل لقطة النظام...' : health?.service ?? 'لا توجد بيانات خدمة'}</span>
        </div>
      </section>

      <QuickActionPanel items={actionItems} testId="dashboard-quick-actions-panel" />

      <section className="stats-grid" data-testid="dashboard-stats-grid">
        <StatCard icon={Activity} label="جاهزية الخلفية" value={health?.status ?? uiTerminology.common.unknown} tone="accent" testId="dashboard-stat-health" />
        <StatCard icon={Cpu} label="المزودات المتاحة" value={providers.length} testId="dashboard-stat-providers" />
        <StatCard icon={BrainCircuit} label="محركات المعرفة" value={engines.length} testId="dashboard-stat-engines" />
        <StatCard icon={Database} label="ملفات المعرفة" value={catalog?.knowledge_files.length ?? 0} testId="dashboard-stat-knowledge-files" />
      </section>

      <section className="content-grid content-grid--dashboard" data-testid="dashboard-content-grid">
        <Card title="الإجراءات المقترحة" subtitle="الخطوات الأكثر منطقية الآن" testId="dashboard-actions-card">
          <SectionHeader title="ما الذي تنصح به المنصة الآن؟" description="توصيات سريعة حسب حالة العمليات والمعرفة داخل النظام." testId="dashboard-actions-header" />
          <div className="dashboard-action-list" data-testid="dashboard-action-list">
            {actionItems.map((item, index) => (
              <NavLink key={item.testId} to={item.path} className="dashboard-action-list__item" data-testid={`dashboard-action-item-${index}`}>
                <div>
                  <strong>{item.title}</strong>
                  <p>{item.description}</p>
                </div>
                <ArrowLeft size={18} strokeWidth={1.6} className="rtl-flip" />
              </NavLink>
            ))}
          </div>
        </Card>

        <Card title="آخر العمليات" subtitle="أحدث ما تم تشغيله داخل المنصة" testId="dashboard-process-snapshot-card">
          {loading ? (
            <div className="skeleton-stack" data-testid="dashboard-processes-loading">
              <SkeletonBlock testId="dashboard-processes-loading-1" />
              <SkeletonBlock testId="dashboard-processes-loading-2" />
              <SkeletonBlock testId="dashboard-processes-loading-3" />
            </div>
          ) : recentProcesses.length ? (
            <div className="route-readiness-list">
              {recentProcesses.map((process: any, index: number) => (
                <div key={process.process_id} className="route-readiness-item" data-testid={`dashboard-recent-process-${index}`}>
                  <div>
                    <span>{process.name}</span>
                    <small>{process.last_run?.updated_at ? new Date(process.last_run.updated_at).toLocaleString() : 'بدون وقت تنفيذ'}</small>
                  </div>
                  <StatusBadge label={process.current_state} tone={process.current_state === 'failed' ? 'error' : process.current_state === 'completed' ? 'active' : 'pending'} testId={`dashboard-recent-process-badge-${index}`} />
                </div>
              ))}
            </div>
          ) : (
            <EmptyState icon={PlayCircle} title="لا توجد عمليات حديثة" description="ابدأ من مساحة العمل أو من قسم النمو والتوصيات لتظهر آخر التشغيلات هنا تلقائيًا." testId="dashboard-processes-empty-state" />
          )}
        </Card>

        <Card title="آخر التوصيات" subtitle="آخر مخرجات المسارات الموحدة" testId="dashboard-recommendations-card">
          <div className="metric-list">
            <div data-testid="dashboard-last-recommendation-name"><span>آخر مسار توصية</span><strong>{recentRecommendationProcess?.name ?? 'لا توجد توصيات حديثة'}</strong></div>
            <div data-testid="dashboard-last-recommendation-state"><span>الحالة</span><strong>{recentRecommendationProcess?.current_state ?? 'idle'}</strong></div>
            <div data-testid="dashboard-last-recommendation-completed"><span>عمليات مكتملة</span><strong>{completedProcesses}</strong></div>
            <div data-testid="dashboard-last-recommendation-failed"><span>عمليات متعثرة</span><strong>{failedProcesses}</strong></div>
          </div>
        </Card>

        <Card title="حالة النظام" subtitle="هل كل شيء جاهز للعمل؟" testId="dashboard-system-snapshot-card">
          {error ? <p className="error-text" data-testid="dashboard-error-text">{error}</p> : null}
          <div className="metric-list">
            <div data-testid="dashboard-metric-active-providers"><span>مزودات مفعلة</span><strong>{activeProviders}</strong></div>
            <div data-testid="dashboard-metric-default-provider"><span>المزود الافتراضي</span><strong>{providers.find((item: any) => item.default_provider)?.provider_id ?? 'غير محدد'}</strong></div>
            <div data-testid="dashboard-metric-engines"><span>المحركات المسجلة</span><strong>{engines.map((item: any) => item.engine_id).slice(0, 4).join(' · ') || 'لا توجد بيانات'}</strong></div>
            <div data-testid="dashboard-metric-system-health"><span>صحة النظام</span><strong>{health?.status ?? 'غير معروف'}</strong></div>
          </div>
        </Card>

        <Card title="ملخص المعرفة" subtitle="لقطة سريعة على جودة قاعدة المعرفة" testId="dashboard-knowledge-summary-card">
          <div className="metric-list">
            <div data-testid="dashboard-knowledge-total"><span>إجمالي العناصر</span><strong>{knowledgeSummary.total ?? 0}</strong></div>
            <div data-testid="dashboard-knowledge-duplicates"><span>تكرارات</span><strong>{knowledgeSummary.duplicates ?? 0}</strong></div>
            <div data-testid="dashboard-knowledge-conflicts"><span>تعارضات</span><strong>{knowledgeSummary.conflicts ?? 0}</strong></div>
            <div data-testid="dashboard-knowledge-orphans"><span>عناصر غير مرتبطة</span><strong>{knowledgeSummary.orphans ?? 0}</strong></div>
          </div>
        </Card>
      </section>
    </div>
  )
}