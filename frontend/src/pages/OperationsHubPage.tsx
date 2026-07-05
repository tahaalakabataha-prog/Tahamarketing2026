import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'
import { uiTerminology } from '../lib/ui-terminology'

const operationsTabs = [
  { to: '/operations/knowledge', label: 'إدارة المعرفة', description: 'إدارة العناصر، التشخيص، والجودة المعرفية.', testId: 'operations-tab-knowledge' },
  { to: '/operations/processes', label: 'إجراءات العمل', description: 'متابعة العمليات الفعلية وحالتها التنفيذية.', testId: 'operations-tab-processes' },
]

export default function OperationsHubPage() {
  return (
    <div className="page-stack" data-testid="operations-hub-page">
      <section className="page-hero" data-testid="operations-hub-hero">
        <div>
          <p className="eyebrow">{uiTerminology.pages.operationsAndKnowledge}</p>
          <h2 className="page-title">تحكم تشغيلي موحد في المعرفة وإجراءات العمل</h2>
          <p className="page-description">هذا القسم مخصص لإدارة المعرفة ومتابعة العمليات من مكان واحد، دون الحاجة للتنقل بين صفحات إدارية متفرقة.</p>
        </div>
      </section>

      <RouteTabs items={operationsTabs} testId="operations-route-tabs" />
      <Outlet />
    </div>
  )
}