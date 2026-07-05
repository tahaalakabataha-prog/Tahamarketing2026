import { NavLink } from 'react-router-dom'

type RouteTabItem = {
  to: string
  label: string
  description: string
  testId: string
}

export function RouteTabs({ items, testId }: { items: RouteTabItem[]; testId: string }) {
  return (
    <div className="route-tabs" data-testid={testId}>
      {items.map((item) => (
        <NavLink
          key={item.testId}
          to={item.to}
          className={({ isActive }) => `route-tab ${isActive ? 'route-tab--active' : ''}`}
          data-testid={item.testId}
        >
          <strong>{item.label}</strong>
          <small>{item.description}</small>
        </NavLink>
      ))}
    </div>
  )
}