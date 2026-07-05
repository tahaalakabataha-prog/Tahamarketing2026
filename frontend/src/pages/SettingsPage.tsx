import { usePlatformSummary } from '../context/platform-context'
import { Card } from '../components/ui/Card'
import { uiTerminology } from '../lib/ui-terminology'

export default function SettingsPage() {
  const { health, providers, catalog, knowledgeOverview, processOverview } = usePlatformSummary() as any
  return (
    <div className="page-stack" data-testid="settings-page">
      <section className="page-hero" data-testid="settings-hero"><div><p className="eyebrow">{uiTerminology.pages.overview}</p><h2 className="page-title">ملخص الإدارة والتحكم من مركز واحد</h2><p className="page-description">هذه الصفحة تمثل الواجهة الموحّدة لمتابعة حالة النظام والمزودات والمعرفة والعمليات، بدل تشتيت الإدارة بين صفحات متعددة.</p></div></section>
      <div className="content-grid content-grid--three">
        <Card title="حالة النظام" subtitle="وضع الخلفية الحالي" testId="settings-system-card"><div className="metric-list"><div data-testid="settings-system-health"><span>الصحة</span><strong>{health?.status ?? 'غير معروف'}</strong></div><div data-testid="settings-system-service"><span>الخدمة</span><strong>{health?.service ?? '—'}</strong></div><div data-testid="settings-processes-total"><span>العمليات</span><strong>{processOverview?.total_processes ?? 0}</strong></div></div></Card>
        <Card title="المزودات" subtitle="ملخص الإدارة الحالية" testId="settings-providers-card"><div className="metric-list"><div data-testid="settings-providers-total"><span>الإجمالي</span><strong>{providers.length}</strong></div><div data-testid="settings-providers-default"><span>الافتراضي</span><strong>{providers.find((item: any) => item.default_provider)?.name ?? '—'}</strong></div></div></Card>
        <Card title="المعرفة" subtitle="ملخص جودة المعرفة والفهرسة" testId="settings-knowledge-card"><div className="metric-list"><div data-testid="settings-knowledge-files"><span>الملفات</span><strong>{catalog?.knowledge_files.length ?? 0}</strong></div><div data-testid="settings-knowledge-engines"><span>المحركات</span><strong>{catalog?.engines.length ?? 0}</strong></div><div data-testid="settings-knowledge-total"><span>العناصر</span><strong>{knowledgeOverview?.summary?.total ?? 0}</strong></div></div></Card>
      </div>
    </div>
  )
}