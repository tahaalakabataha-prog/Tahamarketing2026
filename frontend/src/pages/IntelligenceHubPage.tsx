import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'
import { uiTerminology } from '../lib/ui-terminology'

const intelligenceTabs = [
  { to: '/intelligence/customers', label: 'ذكاء العملاء', description: 'فهم العميل والفرص والخدمات المناسبة.', testId: 'intelligence-tab-customers' },
  { to: '/intelligence/market', label: 'ذكاء السوق', description: 'قراءة السوق والمنافسة والاتجاهات.', testId: 'intelligence-tab-market' },
  { to: '/intelligence/growth', label: 'النمو والتوصيات', description: 'توصيات النمو والخطة التنفيذية.', testId: 'intelligence-tab-growth' },
]

export default function IntelligenceHubPage() {
  return (
    <div className="page-stack" data-testid="intelligence-hub-page">
      <section className="page-hero" data-testid="intelligence-hub-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.intelligence}</p>
          <h2 className="page-title">منطقة واحدة لتحليل العميل والسوق وتحويل النتائج إلى قرارات</h2>
          <p className="page-description">تم تجميع القدرات التحليلية في مسار واحد يخدم فريق التسويق من فهم الحالة وحتى التوصيات ومخرجات النمو.</p>
        </div>
      </section>

      <RouteTabs items={intelligenceTabs} testId="intelligence-route-tabs" />
      <Outlet />
    </div>
  )
}