import { Bell, ChevronLeft, Menu, X } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useEffect, useMemo, useState } from 'react'
import { appRoutes, primaryQuickActions } from '../../lib/navigation'
import { usePlatformSummary } from '../../context/platform-context'
import { StatusBadge } from '../ui/StatusBadge'
import { ThemeToggle } from '../ui/ThemeToggle'

export function AppShell() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const location = useLocation()
  const { notifications } = usePlatformSummary()

  useEffect(() => {
    setMobileNavOpen(false)
    setNotificationsOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (mobileNavOpen) {
      const previous = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      return () => {
        document.body.style.overflow = previous
      }
    }
    return undefined
  }, [mobileNavOpen])

  const breadcrumbs = useMemo(() => {
    // Primary section
    const primary = appRoutes.find(
      (route) => location.pathname === route.path || location.pathname.startsWith(`${route.path}/`),
    )
    if (!primary) return ['مساحة العمل']
    // Active child (if any)
    const child = primary.children?.find((c) => location.pathname === c.path)
    return child ? [primary.name, child.name] : [primary.name]
  }, [location.pathname])

  return (
    <div className="app-shell" data-testid="app-shell">
      <a href="#workspace-main" className="skip-link" data-testid="skip-link">تخطي إلى المحتوى</a>
      <div
        className={`sidebar-backdrop ${mobileNavOpen ? 'sidebar-backdrop--visible' : ''}`}
        data-testid="sidebar-backdrop"
        onClick={() => setMobileNavOpen(false)}
      />

      <div className="shell-main">
        <header className="app-header" data-testid="app-header">
          <div className="header-left">
            <button
              type="button"
              className="icon-button sidebar-toggle"
              onClick={() => setMobileNavOpen((current) => !current)}
              aria-label={mobileNavOpen ? 'إغلاق القائمة' : 'فتح القائمة'}
              aria-expanded={mobileNavOpen}
              data-testid="header-menu-toggle-button"
            >
              {mobileNavOpen ? <X size={18} strokeWidth={1.7} /> : <Menu size={18} strokeWidth={1.7} />}
            </button>
            <nav className="breadcrumbs" aria-label="مسار التنقل" data-testid="header-breadcrumbs">
              {breadcrumbs.map((item, index) => (
                <div key={`${item}-${index}`} className="breadcrumbs__item" data-testid={`breadcrumb-${index}`}>
                  {index > 0 ? <ChevronLeft size={14} className="rtl-flip" /> : null}
                  <span>{item}</span>
                </div>
              ))}
            </nav>
          </div>

          <div className="header-right">
            <ThemeToggle />
            <div className="notifications-area" data-testid="notifications-area">
              <button
                type="button"
                className="notifications-trigger"
                aria-label="الإشعارات"
                aria-expanded={notificationsOpen}
                data-testid="notifications-trigger"
                onClick={() => setNotificationsOpen((current) => !current)}
              >
                <Bell size={18} strokeWidth={1.6} />
                <StatusBadge
                  label={`${notifications.length}`}
                  tone={notifications.length === 0 ? 'muted' : 'active'}
                  testId="notifications-count-badge"
                />
              </button>
              <div
                className={`notifications-dropdown ${notificationsOpen ? 'notifications-dropdown--open' : ''}`}
                role="menu"
                data-testid="notifications-dropdown"
              >
                {notifications.map((notification) => (
                  <div
                    className="notification-item"
                    key={notification.id}
                    data-testid={`notification-item-${notification.id}`}
                  >
                    <StatusBadge
                      label={notification.tone === 'success' ? 'جاهز' : notification.tone === 'warning' ? 'انتبه' : 'معلومة'}
                      tone={notification.tone === 'warning' ? 'pending' : 'active'}
                      testId={`notification-badge-${notification.id}`}
                    />
                    <p>{notification.title}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </header>

        <main className="workspace" id="workspace-main" data-testid="workspace-area">
          <Outlet />
        </main>
      </div>

      <aside
        className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`}
        aria-label="القائمة الرئيسية"
        data-testid="app-sidebar"
      >
        <div className="brand-block" data-testid="brand-block">
          <div className="brand-mark" data-testid="brand-mark">TM</div>
          <div>
            <p className="eyebrow">Taha Marketing Brain</p>
            <h1 className="brand-title" data-testid="brand-title">نظام تشغيل ذكاء الأعمال</h1>
          </div>
        </div>

        <nav className="sidebar-nav" aria-label="أقسام المنصة" data-testid="sidebar-navigation">
          {appRoutes.map((route) => {
            const Icon = route.icon
            const isActive =
              location.pathname === route.path || location.pathname.startsWith(`${route.path}/`)
            return (
              <NavLink
                key={route.path}
                to={route.children?.[0]?.path ?? route.path}
                className={() => `nav-link ${isActive ? 'nav-link--active' : ''}`}
                data-testid={`nav-link-${route.path === '/' ? 'ai-workspace' : route.path.replace('/', '').replace('/', '-')}`}
              >
                <Icon size={18} strokeWidth={1.6} />
                <div>
                  <span>{route.name}</span>
                  <small>{route.description}</small>
                </div>
              </NavLink>
            )
          })}
        </nav>

        <div className="sidebar-footer" data-testid="sidebar-footer">
          <p className="eyebrow">اختصارات</p>
          <div className="quick-grid">
            {primaryQuickActions.map((action) => {
              const Icon = action.icon
              return (
                <NavLink
                  key={action.path}
                  to={action.path}
                  className="quick-action"
                  data-testid={`quick-action-${action.path === '/' ? 'ai-workspace' : action.path.replaceAll('/', '-')}`}
                >
                  <Icon size={16} strokeWidth={1.6} />
                  <span>{action.title}</span>
                </NavLink>
              )
            })}
          </div>
        </div>
      </aside>
    </div>
  )
}
