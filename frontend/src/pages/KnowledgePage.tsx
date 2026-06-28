import { usePlatformSummary } from '../context/platform-context'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'

export default function KnowledgePage() {
  const { catalog } = usePlatformSummary()
  const rows = (catalog?.knowledge_files ?? []).map((file, index) => ({ file, category: file.split('/')[1] ?? 'knowledge', index: index + 1 }))
  return (
    <div className="page-stack" data-testid="knowledge-page">
      <section className="page-hero" data-testid="knowledge-hero"><div><p className="eyebrow">Knowledge</p><h2 className="page-title">فهرس المعرفة المستخدمة داخل المنصة</h2></div></section>
      <Card title="Knowledge Files" subtitle="مأخوذة من Core Intelligence Catalog" testId="knowledge-table-card">
        <DataTable
          testId="knowledge-table"
          rows={rows}
          columns={[
            { key: 'index', label: '#', render: (row) => row.index },
            { key: 'file', label: 'File', render: (row) => row.file },
            { key: 'category', label: 'Category', render: (row) => row.category },
          ]}
        />
      </Card>
    </div>
  )
}
