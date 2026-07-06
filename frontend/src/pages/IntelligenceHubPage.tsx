import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'

const intelligenceTabs = [
  { to: '/intelligence/customers', label: 'ذكاء العملاء', description: 'الشريحة والمخاطر والخدمات.', testId: 'intelligence-tab-customers' },
  { to: '/intelligence/market', label: 'ذكاء السوق', description: 'الفرص والتهديدات والتسعير.', testId: 'intelligence-tab-market' },
  { to: '/intelligence/growth', label: 'النمو والتوصيات', description: 'القرار وخطة النمو.', testId: 'intelligence-tab-growth' },
]

export default function IntelligenceHubPage() {
  return (
    <div className="page-stack" data-testid="intelligence-hub-page">
      <RouteTabs items={intelligenceTabs} testId="intelligence-route-tabs" />
      <Outlet />
    </div>
  )
}
