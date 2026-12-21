import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { PlatformProvider } from './context/platform-context'
import { WorkspaceProvider } from './lib/workspace-context'
import AIWorkspacePage from './pages/AIWorkspacePage'
import ControlCenterPage from './pages/ControlCenterPage'
import CustomerIntelligencePage from './pages/CustomerIntelligencePage'
import IntelligenceHubPage from './pages/IntelligenceHubPage'
import MarketIntelligencePage from './pages/MarketIntelligencePage'
import OperationsHubPage from './pages/OperationsHubPage'
import RecommendationsPage from './pages/RecommendationsPage'
import ProcessesPage from './pages/ProcessesPage'
import KnowledgePage from './pages/KnowledgePage'
import ProvidersPage from './pages/ProvidersPage'
import SettingsPage from './pages/SettingsPage'
import { api } from './lib/api'

function AuthGate({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false)
  const [authenticated, setAuthenticated] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const token = sessionStorage.getItem('taha_access_token')
    if (!token) { setReady(true); return }
    api.get('/auth/me').then(() => setAuthenticated(true)).catch(() => sessionStorage.removeItem('taha_access_token')).finally(() => setReady(true))
  }, [])
  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      const result = await api.post<{ access_token: string }>('/auth/login', { email, password })
      sessionStorage.setItem('taha_access_token', result.access_token)
      setAuthenticated(true)
    } catch (err) { setError(err instanceof Error ? err.message : 'تعذر تسجيل الدخول') }
  }
  if (!ready) return <div className="min-h-screen grid place-items-center" dir="rtl">جارٍ التحقق من الجلسة...</div>
  if (!authenticated) return <main dir="rtl" className="min-h-screen grid place-items-center p-6 bg-slate-950 text-white">
    <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-white/10 bg-slate-900 p-8 shadow-2xl space-y-5">
      <div className="text-center"><h1 className="text-2xl font-bold">طه Marketing Brain</h1><p className="mt-2 text-slate-400">تسجيل الدخول إلى مساحة العمل</p></div>
      <label className="block space-y-2"><span>البريد الإلكتروني</span><input required type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} className="w-full rounded-lg bg-slate-800 border border-slate-700 p-3 text-white" /></label>
      <label className="block space-y-2"><span>كلمة المرور</span><input required type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} className="w-full rounded-lg bg-slate-800 border border-slate-700 p-3 text-white" /></label>
      {error && <p role="alert" className="text-rose-400 text-sm">{error}</p>}
      <button className="w-full rounded-lg bg-fuchsia-700 hover:bg-fuchsia-600 p-3 font-semibold">دخول</button>
    </form>
  </main>
  return <div className="min-h-screen">
    <button type="button" onClick={async () => {
      try { await api.post('/auth/logout', {}) } finally {
        sessionStorage.removeItem('taha_access_token')
        setAuthenticated(false)
      }
    }} className="fixed top-3 left-3 z-[100] rounded-lg border border-slate-300 bg-white/90 px-3 py-2 text-sm text-slate-800 shadow">
      تسجيل الخروج
    </button>
    {children}
  </div>
}

export default function App() {
  return (
    <PlatformProvider>
      <WorkspaceProvider>
        <BrowserRouter>
          <AuthGate>
            <Routes>
              <Route path="/" element={<AppShell />}>
                <Route index element={<AIWorkspacePage />} />
                <Route path="ai-workspace" element={<Navigate to="/" replace />} />
                <Route path="dashboard" element={<Navigate to="/" replace />} />
                <Route path="intelligence" element={<IntelligenceHubPage />}>
                  <Route index element={<Navigate to="/intelligence/customers" replace />} />
                  <Route path="customers" element={<CustomerIntelligencePage />} />
                  <Route path="market" element={<MarketIntelligencePage />} />
                  <Route path="growth" element={<RecommendationsPage />} />
                </Route>
                <Route path="operations" element={<OperationsHubPage />}>
                  <Route index element={<Navigate to="/operations/knowledge" replace />} />
                  <Route path="knowledge" element={<KnowledgePage />} />
                  <Route path="processes" element={<ProcessesPage />} />
                </Route>
                <Route path="control-center" element={<ControlCenterPage />}>
                  <Route index element={<Navigate to="/control-center/overview" replace />} />
                  <Route path="overview" element={<SettingsPage />} />
                  <Route path="ai-providers" element={<ProvidersPage />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AuthGate>
        </BrowserRouter>
      </WorkspaceProvider>
    </PlatformProvider>
  )
}
