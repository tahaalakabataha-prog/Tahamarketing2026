import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'
import { uiTerminology } from '../lib/ui-terminology'

const controlCenterTabs = [
  { to: '/control-center/overview', label: 'نظرة عامة', description: 'صحة النظام وملخص الإعدادات والمعرفة.', testId: 'control-center-tab-overview' },
  { to: '/control-center/ai-providers', label: 'مزودو الذكاء', description: 'إدارة المزودات الحالية من داخل الواجهة.', testId: 'control-center-tab-ai-providers' },
]

export default function ControlCenterPage() {
  return (
    <div className="page-stack" data-testid="control-center-page">
      <section className="page-hero" data-testid="control-center-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.controlCenter}</p>
          <h2 className="page-title">منطقة الإدارة الموحدة للمنصة</h2>
          <p className="page-description">بدل توزيع الإعدادات والإدارة على صفحات منفصلة، تم جمعها هنا في مركز تحكم واحد يدعم المتابعة اليومية والتحكم الإداري الكامل.</p>
        </div>
      </section>

      <RouteTabs items={controlCenterTabs} testId="control-center-route-tabs" />
      <Outlet />
    </div>
  )
}