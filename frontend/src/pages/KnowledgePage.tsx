import { useEffect, useMemo, useState } from 'react'
import { FileText, Save } from 'lucide-react'
import { api } from '../lib/api'
import { Card } from '../components/ui/Card'
import { DataTable } from '../components/ui/DataTable'
import { Button } from '../components/ui/Button'
import { EmptyState } from '../components/ui/EmptyState'
import { FieldGroup, TextArea, TextInput } from '../components/ui/FormField'
import { useToast } from '../lib/toast'

type KnowledgeItem = {
  item_id: string
  path: string
  title: string
  category: string
  body: string
  status: string
  tags: string[]
  references: string[]
  linked_engines: string[]
  duplicate_paths: string[]
  conflict_paths: string[]
  is_orphan: boolean
  last_updated_at: string
}

type KnowledgeCollectionResponse = {
  items: KnowledgeItem[]
  summary: Record<string, number>
}

type KnowledgeDiagnosticsResponse = {
  duplicates: Array<{ path: string; duplicates: string[] }>
  conflicts: Array<{ path: string; conflicts: string[] }>
  orphan_items: Array<{ path: string; title: string }>
}

export default function KnowledgePage() {
  const toast = useToast()
  const [items, setItems] = useState<KnowledgeItem[]>([])
  const [diagnostics, setDiagnostics] = useState<KnowledgeDiagnosticsResponse | null>(null)
  const [summary, setSummary] = useState<Record<string, number>>({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [selectedItem, setSelectedItem] = useState<KnowledgeItem | null>(null)
  const [form, setForm] = useState({ path: '', title: '', category: 'company', body: '', tags: '', status: 'active' })

  const fetchKnowledge = async () => {
    try {
      setLoading(true)
      setError('')
      const [collection, diagnosticsResponse] = await Promise.all([
        api.get<KnowledgeCollectionResponse>('/knowledge/items'),
        api.get<KnowledgeDiagnosticsResponse>('/knowledge/diagnostics'),
      ])
      setItems(collection.items)
      setSummary(collection.summary)
      setDiagnostics(diagnosticsResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تحميل المعرفة.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void fetchKnowledge()
  }, [])

  const filteredItems = useMemo(() => {
    const needle = search.trim().toLowerCase()
    if (!needle) return items
    return items.filter((item) => `${item.title} ${item.path} ${item.category} ${item.body}`.toLowerCase().includes(needle))
  }, [items, search])

  const startCreate = () => {
    setSelectedItem(null)
    setForm({ path: '', title: '', category: 'company', body: '', tags: '', status: 'active' })
  }

  const startProductProfile = () => {
    setSelectedItem(null)
    setForm({
      path: '',
      title: '',
      category: 'marketing-product',
      status: 'active',
      tags: 'منتج, تسويق',
      body: JSON.stringify({
        terms: ['اسم المنتج'],
        category: 'تصنيف المنتج',
        audience: 'الشركات والمؤسسات',
        angle: 'الميزة التسويقية المؤكدة',
        visual: 'وصف صورة المنتج الحقيقية',
        check: 'المواصفات والكمية والسعر',
        channels: ['واتساب الأعمال', 'فيسبوك'],
      }, null, 2),
    })
  }

  const startEdit = (item: KnowledgeItem) => {
    setSelectedItem(item)
    setForm({
      path: item.path,
      title: item.title,
      category: item.category,
      body: item.body,
      tags: item.tags.join(', '),
      status: item.status,
    })
  }

  const saveItem = async () => {
    try {
      setError('')
      const payload = {
        path: form.path,
        title: form.title,
        category: form.category,
        body: form.body,
        tags: form.tags.split(',').map((item) => item.trim()).filter(Boolean),
        status: form.status,
      }
      if (selectedItem) {
        await api.put(`/knowledge/items/${selectedItem.item_id}`, payload)
        toast.success('تم تحديث العنصر')
      } else {
        await api.post('/knowledge/items', payload)
        toast.success('تم إنشاء العنصر')
      }
      await fetchKnowledge()
      startCreate()
    } catch (err) {
      const message = err instanceof Error ? err.message : 'تعذر حفظ عنصر المعرفة.'
      setError(message)
      toast.error(message)
    }
  }

  const archiveItem = async (item: KnowledgeItem) => {
    try {
      setError('')
      await api.post(`/knowledge/items/${item.item_id}/archive`, { status: item.status === 'archived' ? 'active' : 'archived' })
      toast.success(item.status === 'archived' ? 'تم تفعيل العنصر' : 'تم أرشفة العنصر')
      await fetchKnowledge()
    } catch (err) {
      const message = err instanceof Error ? err.message : 'تعذر تغيير حالة الأرشفة.'
      setError(message)
      toast.error(message)
    }
  }

  const deleteItem = async (item: KnowledgeItem) => {
    try {
      setError('')
      await api.delete(`/knowledge/items/${item.item_id}`)
      toast.success('تم حذف العنصر')
      await fetchKnowledge()
      if (selectedItem?.item_id === item.item_id) {
        startCreate()
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'تعذر حذف عنصر المعرفة.'
      setError(message)
      toast.error(message)
    }
  }

  return (
    <div className="page-stack" data-testid="knowledge-page">
      <section className="page-hero section-lead" data-testid="knowledge-hero">
        <div>
          <p className="eyebrow">إدارة المعرفة</p>
          <h2 className="page-title">أدر المعرفة كجزء من التشغيل اليومي</h2>
          <p className="page-description">أنشئ عناصر جديدة، تعقّب التكرارات والتعارضات، وحافظ على جودة قاعدة المعرفة.</p>
        </div>
      </section>
      {error ? <p className="error-text" data-testid="knowledge-error-text">{error}</p> : null}

      <section className="stats-grid" data-testid="knowledge-stats-grid">
        {[
          ['إجمالي العناصر', summary.total ?? 0],
          ['العناصر النشطة', summary.active ?? 0],
          ['العناصر المؤرشفة', summary.archived ?? 0],
          ['التكرارات المكتشفة', summary.duplicates ?? 0],
        ].map(([label, value], index) => (
          <div className="stat-card" key={String(label)} data-testid={`knowledge-stat-${index}`}>
            <div>
              <p className="stat-card__label">{label}</p>
              <strong className="stat-card__value">{value}</strong>
            </div>
          </div>
        ))}
      </section>

      <div className="content-grid content-grid--two" data-testid="knowledge-management-grid">
        <Card
          title={selectedItem ? 'تعديل عنصر معرفة' : 'إنشاء عنصر معرفة'}
          subtitle="تعديل مباشر على مصدر الحقيقة الحالي"
          testId="knowledge-editor-card"
          action={<Button variant="secondary" onClick={startCreate} data-testid="knowledge-new-item-button">عنصر جديد</Button>}
        >
          <div className="button-row"><Button variant="secondary" onClick={startProductProfile}>قالب معرفة منتج تسويقي</Button></div>\n          <p className="page-description">اختر القالب لتحديد اسم المنتج والجمهور والميزة المؤكدة. استخدم المسار بصيغة knowledge/marketing-product/product-name.md.</p>\n          <div className="form-grid">
            <FieldGroup label="المسار" testId="knowledge-path-field">
              <TextInput value={form.path} onChange={(event) => setForm({ ...form, path: event.target.value })} testId="knowledge-path-input" />
            </FieldGroup>
            <FieldGroup label="العنوان" testId="knowledge-title-field">
              <TextInput value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} testId="knowledge-title-input" />
            </FieldGroup>
            <FieldGroup label="التصنيف" testId="knowledge-category-field">
              <TextInput value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} testId="knowledge-category-input" />
            </FieldGroup>
            <FieldGroup label="الوسوم" testId="knowledge-tags-field">
              <TextInput value={form.tags} onChange={(event) => setForm({ ...form, tags: event.target.value })} testId="knowledge-tags-input" />
            </FieldGroup>
            <FieldGroup label="المحتوى" testId="knowledge-body-field">
              <TextArea rows={10} className="knowledge-body-textarea" value={form.body} onChange={(event) => setForm({ ...form, body: event.target.value })} testId="knowledge-body-input" />
            </FieldGroup>
          </div>
          <div className="button-row">
            <Button icon={Save} onClick={saveItem} loading={loading} data-testid="knowledge-save-button">{selectedItem ? 'حدّث العنصر' : 'أنشئ العنصر'}</Button>
          </div>
        </Card>

        <Card title="تشخيص المعرفة" subtitle="كشف المخاطر المعرفية الحالية" testId="knowledge-diagnostics-card">
          <div className="metric-list">
            <div data-testid="knowledge-diagnostics-duplicates"><span>مجموعات التكرار</span><strong>{diagnostics?.duplicates.length ?? 0}</strong></div>
            <div data-testid="knowledge-diagnostics-conflicts"><span>مجموعات التعارض</span><strong>{diagnostics?.conflicts.length ?? 0}</strong></div>
            <div data-testid="knowledge-diagnostics-orphans"><span>العناصر غير المرتبطة</span><strong>{diagnostics?.orphan_items.length ?? 0}</strong></div>
          </div>
          <div className="pill-list" data-testid="knowledge-diagnostics-list">
            {(diagnostics?.duplicates ?? []).slice(0, 4).map((item, index) => (
              <span className="data-pill" key={`duplicate-${index}`} data-testid={`knowledge-duplicate-pill-${index}`}>{item.path}</span>
            ))}
            {(diagnostics?.conflicts ?? []).slice(0, 4).map((item, index) => (
              <span className="data-pill" key={`conflict-${index}`} data-testid={`knowledge-conflict-pill-${index}`}>{item.path}</span>
            ))}
            {(diagnostics?.orphan_items ?? []).slice(0, 4).map((item, index) => (
              <span className="data-pill" key={`orphan-${index}`} data-testid={`knowledge-orphan-pill-${index}`}>{item.path}</span>
            ))}
          </div>
        </Card>
      </div>

      <Card title="سجل المعرفة" subtitle="بحث وإدارة وتشخيص جميع عناصر المعرفة" testId="knowledge-table-card">
        <div className="field-group" data-testid="knowledge-search-wrapper" style={{ marginBottom: 'var(--space-4)' }}>
          <span className="field-group__label" data-testid="knowledge-search-label">بحث</span>
          <TextInput
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="ابحث بالعنوان أو المسار أو التصنيف..."
            testId="knowledge-search-input"
          />
        </div>
        {filteredItems.length === 0 && !loading ? (
          <EmptyState
            icon={FileText}
            title={search ? 'لا نتائج مطابقة' : 'لا توجد عناصر بعد'}
            description={search ? 'جرّب كلمات مختلفة أو امسح البحث لعرض كل العناصر.' : 'ابدأ بإنشاء أول عنصر معرفة من الأعلى.'}
            testId="knowledge-table-empty"
          />
        ) : (
        <DataTable
          testId="knowledge-table"
          rows={filteredItems}
          columns={[
            { key: 'title', label: 'العنوان', render: (row) => row.title },
            { key: 'path', label: 'المسار', render: (row) => row.path },
            { key: 'category', label: 'التصنيف', render: (row) => row.category },
            { key: 'status', label: 'الحالة', render: (row) => row.status },
            { key: 'updated', label: 'آخر تحديث', render: (row) => new Date(row.last_updated_at).toLocaleString() },
            { key: 'signals', label: 'الإشارات', render: (row) => [row.duplicate_paths.length ? 'تكرار' : '', row.conflict_paths.length ? 'تعارض' : '', row.is_orphan ? 'غير مرتبط' : ''].filter(Boolean).join(' · ') || 'سليم' },
            {
              key: 'actions',
              label: 'الإجراءات',
              render: (row) => (
                <div className="pill-list" data-testid={`knowledge-row-actions-${row.item_id}`}>
                  <Button variant="secondary" size="sm" onClick={() => startEdit(row)} data-testid={`knowledge-edit-${row.item_id}`}>تعديل</Button>
                  <Button variant="ghost" size="sm" onClick={() => archiveItem(row)} data-testid={`knowledge-archive-${row.item_id}`}>{row.status === 'archived' ? 'تفعيل' : 'أرشفة'}</Button>
                  <Button variant="ghost" size="sm" onClick={() => deleteItem(row)} data-testid={`knowledge-delete-${row.item_id}`}>حذف</Button>
                </div>
              ),
            },
          ]}
        />
        )}
      </Card>
    </div>
  )
}
