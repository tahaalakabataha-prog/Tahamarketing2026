import type { LucideIcon } from 'lucide-react'
import { NavLink } from 'react-router-dom'

type QuickActionItem = {
  title: string
  description: string
  path: string
  icon: LucideIcon
  testId: string
}

export function QuickActionPanel({ items, testId }: { items: QuickActionItem[]; testId: string }) {
  return (
    <div className="quick-action-panel" data-testid={testId}>
      {items.map((item) => {
        const Icon = item.icon
        return (
          <NavLink key={item.testId} to={item.path} className="quick-action-panel__item" data-testid={item.testId}>
            <div className="quick-action-panel__icon"><Icon size={18} strokeWidth={1.6} /></div>
            <div>
              <strong>{item.title}</strong>
              <p>{item.description}</p>
            </div>
          </NavLink>
        )
      })}
    </div>
  )
}