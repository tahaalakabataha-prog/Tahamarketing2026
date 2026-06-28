import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'

const mockProcesses = [
  { process: 'Recommendation Process', state: 'Ready', capabilities: 'customer_intelligence → market_intelligence → recommendation_intelligence' },
  { process: 'Recommendation Pricing Process', state: 'Ready', capabilities: 'customer_intelligence → market_pricing_intelligence → recommendation_pricing_intelligence' },
  { process: 'Market Analysis Process', state: 'Ready', capabilities: 'market_intelligence' },
]

export default function ProcessesPage() {
  return (
    <div className="page-stack" data-testid="processes-page">
      <section className="page-hero" data-testid="processes-hero">
        <div>
          <p className="eyebrow">Business Processes</p>
          <h2 className="page-title">عمليات أعمال قابلة للتوسع فوق القدرات</h2>
          <p className="page-description">تعرض هذه الصفحة بيانات منظمة مؤقتة لأن API القراءة المباشرة للعمليات غير متوفرة بعد.</p>
        </div>
      </section>
      <Card title="Registered Processes" subtitle="عرض تحضيري لطبقة العمليات" testId="processes-table-card">
        <DataTable
          testId="processes-table"
          rows={mockProcesses}
          columns={[
            { key: 'process', label: 'Process', render: (row) => row.process },
            { key: 'state', label: 'State', render: (row) => row.state },
            { key: 'capabilities', label: 'Capabilities', render: (row) => row.capabilities },
          ]}
        />
      </Card>
    </div>
  )
}
