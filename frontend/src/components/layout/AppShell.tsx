import { Bell, ChevronLeft, Compass, Menu, Search, X } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useEffect, useMemo, useState } from 'react'
import { appRoutes, primaryQuickActions } from '../../lib/navigation'
import { usePlatformSummary } from '../../context/platform-context'
import { StatusBadge } from '../ui/StatusBadge'
import { QuickActionPanel } from '../ui/QuickActionPanel'
import { ThemeToggle } from '../ui/ThemeToggle'

export function AppShell() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const location = useLocation()
  const { notifications, processOverview, knowledgeOverview } = usePlatformSummary() as any

  // Close drawers on route change
  useEffect(() => {
    setMobileNavOpen(false)
    setNotificationsOpen(false)
  }, [location.pathname])

  // Prevent background scroll while mobile drawer open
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
    const current = appRoutes.find(
      (route) => location.pathname === route.path || location.pathname.startsWith(`${route.path}/`),
    )
    return ['نظام التشغيل', current?.name ?? 'مساحة العمل']
  }, [location.pathname])

  const showWorkspaceQuickActions = location.pathname === '/' || location.pathname === '/ai-workspace'

  const highlightedQuickActions = useMemo(
    () =>
      primaryQuickActions.map((action, index) => ({
        ...action,
        description:
          index === 0
            ? 'ابدأ من هنا ثم انتقل وفق رحلة العمل اليومية'
            : index === 1
              ? 'الوصول المباشر إلى مخرجات النمو والتوصيات'
              : index === 2
                ? 'ابدأ بفهم العميل قبل أي قرار'
                : index === 3
                  ? 'انتقل إلى قراءة السوق والفرص'
                  : 'كل التحكم الإداري من مكان واحد',
        testId: `shell-quick-action-${index}`,
      })),
    [],
  )

  const statusSummary = useMemo(
    () => ({
      processes: processOverview?.status_counts?.completed ?? 0,
      knowledge: knowledgeOverview?.summary?.total ?? 0,
    }),
    [processOverview, knowledgeOverview],
  )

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
                <div key={item} className="breadcrumbs__item" data-testid={`breadcrumb-${index}`}>
                  {index > 0 ? <ChevronLeft size={14} className="rtl-flip" /> : null}
                  <span>{item}</span>
                </div>
              ))}
            </nav>
          </div>

          <div className="header-right">
            <div className="header-search" data-testid="header-search-box" aria-hidden="true">
              <Search size={16} />
              <span>ابدأ من مساحة العمل أو انتقل مباشرة لأكثر المهام استخدامًا</span>
            </div>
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
                {notifications.map((notification: any) => (
                  <div
                    className="notification-item"
                    key={notification.id}
                    data-testid={`notification-item-${notification.id}`}
                  >
                    <StatusBadge
                      label={notification.tone === 'success' ? 'جاهز' : notification.tone === 'warning' ? 'انتبه' : 'معلومة'}
                      tone={notification.tone === 'warning' ? 'pending' : notification.tone === 'success' ? 'active' : 'active'}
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
          {showWorkspaceQuickActions ? (
            <QuickActionPanel items={highlightedQuickActions} testId="workspace-top-quick-actions" />
          ) : (
            <div hidden data-testid="workspace-top-quick-actions" />
          )}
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
            <h1 className="brand-title" data-testid="brand-title">نظام تشغيل ذكاء الأعمال والتسويق</h1>
          </div>
        </div>

        <div className="sidebar-focus-card" data-testid="sidebar-focus-card">
          <div className="sidebar-focus-card__icon"><Compass size={18} strokeWidth={1.6} /></div>
          <div>
            <strong data-testid="sidebar-focus-title">ابدأ من مساحة العمل</strong>
            <p data-testid="sidebar-focus-description">
              المنصة الآن منظّمة حسب رحلة الاستخدام: بدءًا من الطلب، ثم التحليل، ثم العمليات، ثم التحكم الإداري.
            </p>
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
                  {route.children?.length ? (
                    <div
                      className="nav-link__children"
                      data-testid={`nav-link-children-${route.path.replace('/', '').replace('/', '-') || 'root'}`}
                    >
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
          <div className="sidebar-summary" data-testid="sidebar-summary">
            <div data-testid="sidebar-summary-processes">
              <span>عمليات مكتملة</span><strong>{statusSummary.processes}</strong>
            </div>
            <div data-testid="sidebar-summary-knowledge">
              <span>عناصر معرفة</span><strong>{statusSummary.knowledge}</strong>
            </div>
          </div>
        </div>
      </aside>
    </div>
  )
}
