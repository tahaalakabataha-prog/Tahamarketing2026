import { Bell, ChevronRight, Compass, Menu, Search } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useMemo, useState } from 'react'
import { appRoutes, primaryQuickActions } from '../../lib/navigation'
import { usePlatformSummary } from '../../context/platform-context'
import { Button } from '../ui/Button'
import { StatusBadge } from '../ui/StatusBadge'
import { QuickActionPanel } from '../ui/QuickActionPanel'

export function AppShell() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const location = useLocation()
  const { notifications, processOverview, knowledgeOverview } = usePlatformSummary() as any

  const breadcrumbs = useMemo(() => {
    const current = appRoutes.find((route) => location.pathname === route.path || location.pathname.startsWith(`${route.path}/`))
    return ['نظام التشغيل', current?.name ?? 'مساحة العمل']
  }, [location.pathname])

  const highlightedQuickActions = useMemo(
    () => primaryQuickActions.map((action, index) => ({ ...action, description: index === 0 ? 'ابدأ من هنا ثم انتقل وفق رحلة العمل اليومية' : index === 1 ? 'الوصول المباشر إلى مخرجات النمو والتوصيات' : index === 2 ? 'ابدأ بفهم العميل قبل أي قرار' : index === 3 ? 'انتقل إلى قراءة السوق والفرص' : 'كل التحكم الإداري من مكان واحد', testId: `shell-quick-action-${index}` })),
    [],
  )

  const statusSummary = useMemo(() => ({
    processes: processOverview?.status_counts?.completed ?? 0,
    knowledge: knowledgeOverview?.summary?.total ?? 0,
  }), [processOverview, knowledgeOverview])

  return (
    <div className="app-shell" data-testid="app-shell">
      <aside className={`sidebar ${mobileNavOpen ? 'sidebar--open' : ''}`} data-testid="app-sidebar">
        <div className="brand-block" data-testid="brand-block">
          <div className="brand-mark" data-testid="brand-mark">TM</div>
          <div>
            <p className="eyebrow">Taha Marketing Brain</p>
            <h1 className="brand-title" data-testid="brand-title">نظام تشغيل ذكاء الأعمال والتسويق</h1>
          </div>
        </div>

        <div className="sidebar-focus-card" data-testid="sidebar-focus-card">
          <div className="sidebar-focus-card__icon"><Compass size={18} strokeWidth={1.5} /></div>
          <div>
            <strong data-testid="sidebar-focus-title">ابدأ من مساحة العمل</strong>
            <p data-testid="sidebar-focus-description">المنصة الآن منظّمة حسب رحلة الاستخدام: بدءًا من الطلب، ثم التحليل، ثم العمليات، ثم التحكم الإداري.</p>
          </div>
        </div>

        <nav className="sidebar-nav" data-testid="sidebar-navigation">
          {appRoutes.map((route) => {
            const Icon = route.icon
            return (
              <NavLink
                key={route.path}
                to={route.children?.[0]?.path ?? route.path}
                className={() => `nav-link ${location.pathname === route.path || location.pathname.startsWith(`${route.path}/`) ? 'nav-link--active' : ''}`}
                data-testid={`nav-link-${route.path === '/' ? 'ai-workspace' : route.path.replace('/', '').replace('/', '-')}`}
                onClick={() => setMobileNavOpen(false)}
              >
                <Icon size={18} strokeWidth={1.5} />
                <div>
                  <span>{route.name}</span>
                  <small>{route.description}</small>
                  {route.children?.length ? (
                    <div className="nav-link__children" data-testid={`nav-link-children-${route.path.replace('/', '').replace('/', '-') || 'root'}`}>
                      {route.children.map((child) => (
                        <span key={child.path}>{child.name}</span>
                      ))}
                    </div>
                  ) : null}
                </div>
              </NavLink>
            )
          })}
        </nav>

        <div className="sidebar-footer" data-testid="sidebar-footer">
          <p className="eyebrow">الإجراءات السريعة</p>
          <div className="quick-grid">
            {primaryQuickActions.map((action) => {
              const Icon = action.icon
              return (
                <NavLink key={action.path} to={action.path} className="quick-action" data-testid={`quick-action-${action.path === '/' ? 'ai-workspace' : action.path.replaceAll('/', '-')}`}>
                  <Icon size={16} strokeWidth={1.5} />
                  <span>{action.title}</span>
                </NavLink>
              )
            })}
          </div>
          <div className="sidebar-summary" data-testid="sidebar-summary">
            <div data-testid="sidebar-summary-processes"><span>عمليات مكتملة</span><strong>{statusSummary.processes}</strong></div>
            <div data-testid="sidebar-summary-knowledge"><span>عناصر معرفة</span><strong>{statusSummary.knowledge}</strong></div>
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
              <span>ابدأ من مساحة العمل أو انتقل مباشرة لأكثر المهام استخدامًا</span>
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
                      label={notification.tone === 'success' ? 'جاهز' : notification.tone === 'warning' ? 'انتبه' : 'معلومة'}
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
          <QuickActionPanel items={highlightedQuickActions} testId="workspace-top-quick-actions" />
          <Outlet />
        </main>
      </div>
    </div>
  )
}