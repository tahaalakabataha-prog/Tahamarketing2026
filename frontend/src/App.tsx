import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { PlatformProvider } from './context/platform-context'
import { WorkspaceProvider } from './lib/workspace-context'
import DashboardPage from './pages/DashboardPage'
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

export default function App() {
  return (
    <PlatformProvider>
      <WorkspaceProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<AppShell />}>
              <Route index element={<AIWorkspacePage />} />
              <Route path="ai-workspace" element={<AIWorkspacePage />} />
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="intelligence" element={<IntelligenceHubPage />}>
                <Route path="customers" element={<CustomerIntelligencePage />} />
                <Route path="market" element={<MarketIntelligencePage />} />
                <Route path="growth" element={<RecommendationsPage />} />
              </Route>
              <Route path="operations" element={<OperationsHubPage />}>
                <Route path="knowledge" element={<KnowledgePage />} />
                <Route path="processes" element={<ProcessesPage />} />
              </Route>
              <Route path="control-center" element={<ControlCenterPage />}>
                <Route path="overview" element={<SettingsPage />} />
                <Route path="ai-providers" element={<ProvidersPage />} />
              </Route>
            </Route>
          </Routes>
        </BrowserRouter>
      </WorkspaceProvider>
    </PlatformProvider>
  )
}
