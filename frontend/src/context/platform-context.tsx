import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../lib/api'

type HealthResponse = { status: string; service: string }
type ProviderRecord = { provider_id: string; name?: string; enabled: boolean; default_provider: boolean; status: string; supported_capabilities: string[] }
type CatalogResponse = { engines: Array<{ engine_id: string; category: string; knowledge_files: string[] }>; knowledge_files: string[] }
type ProcessStepSnapshot = { capability_id: string; service_plugin_key: string; operation: string; order: number; status: string; started_at: string | null; completed_at: string | null; error_message: string | null }
type ProcessRunRecord = { run_id: string; context_id: string; process_id: string; name: string; description: string; api_path: string; operation: string; state: string; started_at: string; updated_at: string; completed_at: string | null; required_capabilities: string[]; execution_sequence: string[]; completed_capabilities: string[]; failed_capabilities: string[]; executed_services: string[]; errors: Array<{ service_key: string; error_type: string; message: string }>; steps: ProcessStepSnapshot[] }
type ProcessState = { process_id: string; name: string; description: string; required_capabilities: string[]; execution_sequence: string[]; current_state: string; last_run: ProcessRunRecord | null }
type ProcessOverview = { total_processes: number; status_counts: Record<string, number>; processes: ProcessState[] }
type KnowledgeCollectionResponse = { items: Array<{ item_id: string; path: string; title: string; category: string; status: string; duplicate_paths: string[]; conflict_paths: string[]; is_orphan: boolean }>; summary: Record<string, number> }

type PlatformSummary = {
  loading: boolean
  error: string | null
  health: HealthResponse | null
  providers: ProviderRecord[]
  catalog: CatalogResponse | null
  processOverview: ProcessOverview | null
  knowledgeOverview: KnowledgeCollectionResponse | null
  notifications: Array<{ id: string; title: string; tone: 'info' | 'success' | 'warning' }>
  refresh: () => Promise<void>
}

const PlatformContext = createContext<PlatformSummary | null>(null)

export function PlatformProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [providers, setProviders] = useState<ProviderRecord[]>([])
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null)
  const [processOverview, setProcessOverview] = useState<ProcessOverview | null>(null)
  const [knowledgeOverview, setKnowledgeOverview] = useState<KnowledgeCollectionResponse | null>(null)

  const refresh = useCallback(async () => {
    try {
      setLoading(true)
      setError(null)
      const [healthData, providersData, catalogData, processOverviewData, knowledgeOverviewData] = await Promise.all([
        api.get<HealthResponse>('/health'),
        api.get<ProviderRecord[]>('/ai/providers'),
        api.get<CatalogResponse>('/core-intelligence/catalog'),
        api.get<ProcessOverview>('/business-processes/overview'),
        api.get<KnowledgeCollectionResponse>('/knowledge/items'),
      ])
      setHealth(healthData)
      setProviders(providersData)
      setCatalog(catalogData)
      setProcessOverview(processOverviewData)
      setKnowledgeOverview(knowledgeOverviewData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تحميل حالة المنصة.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const notifications: PlatformSummary['notifications'] = useMemo(() => {
    const activeProviders = providers.filter((item) => item.enabled).length
    const completedProcesses = processOverview?.status_counts.completed ?? 0
    const failedProcesses = processOverview?.status_counts.failed ?? 0
    const duplicateKnowledge = knowledgeOverview?.summary.duplicates ?? 0
    return [
      { id: 'backend', title: health?.status === 'ok' ? 'الخلفية تعمل بشكل طبيعي.' : 'تحقق من خدمة الخلفية.', tone: health?.status === 'ok' ? 'success' : 'warning' },
      { id: 'providers', title: `عدد المزودات المفعلة: ${activeProviders}`, tone: activeProviders > 0 ? 'info' : 'warning' },
      { id: 'knowledge', title: `ملفات المعرفة المفهرسة: ${catalog?.knowledge_files.length ?? 0}`, tone: 'info' as const },
      { id: 'processes', title: `العمليات المكتملة: ${completedProcesses} | المتعثرة: ${failedProcesses}`, tone: failedProcesses > 0 ? 'warning' : 'info' },
      { id: 'knowledge-risk', title: `التكرارات المعرفية المكتشفة: ${duplicateKnowledge}`, tone: duplicateKnowledge > 0 ? 'warning' : 'info' },
    ]
  }, [health, providers, catalog, processOverview, knowledgeOverview])

  const value = useMemo(
    () => ({ loading, error, health, providers, catalog, processOverview, knowledgeOverview, notifications, refresh }),
    [loading, error, health, providers, catalog, processOverview, knowledgeOverview, notifications],
  )

  return <PlatformContext.Provider value={value}>{children}</PlatformContext.Provider>
}

export function usePlatformSummary() {
  const context = useContext(PlatformContext)
  if (!context) {
    throw new Error('usePlatformSummary must be used within PlatformProvider')
  }
  return context
}