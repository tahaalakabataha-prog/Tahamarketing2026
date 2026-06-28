import { Bell, ChevronRight, Menu, Search } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useMemo, useState } from 'react'
import { appRoutes, primaryQuickActions } from '../../lib/navigation'
import { usePlatformSummary } from '../../context/platform-context'
import { Button } from '../ui/Button'
import { StatusBadge } from '../ui/StatusBadge'

export function AppShell() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const location = useLocation()
  const { notifications } = usePlatformSummary()

  const breadcrumbs = useMemo(() => {
    const current = appRoutes.find((route) => route.path === location.pathname)
    return ['Platform', current?.name ?? 'Workspace']
  }, [location.pathname])

  return (
    <div className="app-shell" data-testid="app-shell">
      <aside className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`} data-testid="app-sidebar">
        <div className="brand-block" data-testid="brand-block">
          <div className="brand-mark" data-testid="brand-mark">TM</div>
          <div>
            <p className="eyebrow">Taha Marketing Brain</p>
            <h1 className="brand-title" data-testid="brand-title">Product Foundation</h1>
          </div>
        </div>

        <nav className="sidebar-nav" data-testid="sidebar-navigation">
          {appRoutes.map((route) => {
            const Icon = route.icon
            return (
              <NavLink
                key={route.path}
                to={route.path}
                className={({ isActive }) => `nav-link ${isActive ? 'nav-link--active' : ''}`}
                data-testid={`nav-link-${route.path === '/' ? 'dashboard' : route.path.replace('/', '')}`}
                onClick={() => setMobileNavOpen(false)}
              >
                <Icon size={18} strokeWidth={1.5} />
                <div>
                  <span>{route.name}</span>
                  <small>{route.description}</small>
                </div>
              </NavLink>
            )
          })}
        </nav>

        <div className="sidebar-footer" data-testid="sidebar-footer">
          <p className="eyebrow">Quick Actions</p>
          <div className="quick-grid">
            {primaryQuickActions.map((action) => {
              const Icon = action.icon
              return (
                <NavLink key={action.path} to={action.path} className="quick-action" data-testid={`quick-action-${action.path.replace('/', '')}`}>
                  <Icon size={16} strokeWidth={1.5} />
                  <span>{action.title}</span>
                </NavLink>
              )
            })}
          </div>
        </div>
      </aside>

      <div className="shell-main">
        <header className="app-header" data-testid="app-header">
          <div className="header-left">
            <Button variant="ghost" onClick={() => setMobileNavOpen((current) => !current)} data-testid="header-menu-toggle-button">
              <Menu size={18} />
            </Button>
            <div className="breadcrumbs" data-testid="header-breadcrumbs">
              {breadcrumbs.map((item, index) => (
                <div key={item} className="breadcrumbs__item" data-testid={`breadcrumb-${index}`}>
                  {index > 0 ? <ChevronRight size={14} /> : null}
                  <span>{item}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="header-right">
            <div className="header-search" data-testid="header-search-box">
              <Search size={16} />
              <span>ابحث في الصفحات والقدرات والواجهات</span>
            </div>
            <div className="notifications-area" data-testid="notifications-area">
              <button className="notifications-trigger" data-testid="notifications-trigger" onClick={() => setNotificationsOpen((current) => !current)}>
                <Bell size={18} strokeWidth={1.5} />
                <StatusBadge label={`${notifications.length}`} tone="active" testId="notifications-count-badge" />
              </button>
              <div className={`notifications-dropdown ${notificationsOpen ? 'notifications-dropdown--open' : ''}`} data-testid="notifications-dropdown">
                {notifications.map((notification) => (
                  <div className="notification-item" key={notification.id} data-testid={`notification-item-${notification.id}`}>
                    <StatusBadge
                      label={notification.tone === 'success' ? 'Live' : notification.tone === 'warning' ? 'Watch' : 'Info'}
                      tone={notification.tone === 'success' ? 'active' : notification.tone === 'warning' ? 'pending' : 'active'}
                      testId={`notification-badge-${notification.id}`}
                    />
                    <p>{notification.title}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </header>

        <main className="workspace" data-testid="workspace-area">
          <Outlet />
        </main>
      </div>
    </div>
  )
}