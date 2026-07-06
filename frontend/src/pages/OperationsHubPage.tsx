import { Outlet } from 'react-router-dom'
import { RouteTabs } from '../components/ui/RouteTabs'

const operationsTabs = [
  { to: '/operations/knowledge', label: 'إدارة المعرفة', description: 'العناصر · التشخيص · الجودة.', testId: 'operations-tab-knowledge' },
  { to: '/operations/processes', label: 'إجراءات العمل', description: 'العمليات وحالتها التنفيذية.', testId: 'operations-tab-processes' },
]

export default function OperationsHubPage() {
  return (
    <div className="page-stack" data-testid="operations-hub-page">
      <RouteTabs items={operationsTabs} testId="operations-route-tabs" />
      <Outlet />
    </div>
  )
}
