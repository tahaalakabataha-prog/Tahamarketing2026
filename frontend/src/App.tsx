import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { PlatformProvider } from './context/platform-context'
import DashboardPage from './pages/DashboardPage'
import AIWorkspacePage from './pages/AIWorkspacePage'
import CustomerIntelligencePage from './pages/CustomerIntelligencePage'
import MarketIntelligencePage from './pages/MarketIntelligencePage'
import RecommendationsPage from './pages/RecommendationsPage'
import ProcessesPage from './pages/ProcessesPage'
import KnowledgePage from './pages/KnowledgePage'
import ProvidersPage from './pages/ProvidersPage'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  return (
    <PlatformProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route index element={<AIWorkspacePage />} />
            <Route path="ai-workspace" element={<AIWorkspacePage />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="customer-intelligence" element={<CustomerIntelligencePage />} />
            <Route path="market-intelligence" element={<MarketIntelligencePage />} />
            <Route path="recommendations" element={<RecommendationsPage />} />
            <Route path="processes" element={<ProcessesPage />} />
            <Route path="knowledge" element={<KnowledgePage />} />
            <Route path="providers" element={<ProvidersPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </PlatformProvider>
  )
}
