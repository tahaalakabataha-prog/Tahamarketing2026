import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'

const controlCenterTabs = [
  { to: '/control-center/overview', label: 'نظرة عامة', description: 'صحة النظام والملخصات.', testId: 'control-center-tab-overview' },
  { to: '/control-center/ai-providers', label: 'مزودو الذكاء', description: 'إدارة المزودات والقدرات.', testId: 'control-center-tab-ai-providers' },
]

export default function ControlCenterPage() {
  return (
    <div className="page-stack" data-testid="control-center-page">
      <RouteTabs items={controlCenterTabs} testId="control-center-route-tabs" />
      <Outlet />
    </div>
  )
}
