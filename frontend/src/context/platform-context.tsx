import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../lib/api'

type HealthResponse = { status: string; service: string }
type ProviderRecord = { provider_id: string; name?: string; enabled: boolean; default_provider: boolean; status: string; supported_capabilities: string[] }
type CatalogResponse = { engines: Array<{ engine_id: string; category: string; knowledge_files: string[] }>; knowledge_files: string[] }

type PlatformSummary = {
  loading: boolean
  error: string | null
  health: HealthResponse | null
  providers: ProviderRecord[]
  catalog: CatalogResponse | null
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

  const refresh = async () => {
    try {
      setLoading(true)
      setError(null)
      const [healthData, providersData, catalogData] = await Promise.all([
        api.get<HealthResponse>('/health'),
        api.get<ProviderRecord[]>('/ai/providers'),
        api.get<CatalogResponse>('/core-intelligence/catalog'),
      ])
      setHealth(healthData)
      setProviders(providersData)
      setCatalog(catalogData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر تحميل حالة المنصة.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const notifications: PlatformSummary['notifications'] = useMemo(() => {
    const activeProviders = providers.filter((item) => item.enabled).length
    return [
      { id: 'backend', title: health?.status === 'ok' ? 'الخلفية تعمل بشكل طبيعي.' : 'تحقق من خدمة الخلفية.', tone: health?.status === 'ok' ? 'success' : 'warning' },
      { id: 'providers', title: `عدد المزودات المفعلة: ${activeProviders}`, tone: activeProviders > 0 ? 'info' : 'warning' },
      { id: 'knowledge', title: `ملفات المعرفة المفهرسة: ${catalog?.knowledge_files.length ?? 0}`, tone: 'info' as const },
    ]
  }, [health, providers, catalog])

  const value = useMemo(
    () => ({ loading, error, health, providers, catalog, notifications, refresh }),
    [loading, error, health, providers, catalog, notifications],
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