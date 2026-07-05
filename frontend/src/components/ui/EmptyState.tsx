import type { LucideIcon } from 'lucide-react'

type EmptyStateProps = {
  icon: LucideIcon
  title: string
  description: string
  actionLabel?: string
  onAction?: () => void
  testId: string
}

export function EmptyState({ icon: Icon, title, description, actionLabel, onAction, testId }: EmptyStateProps) {
  return (
    <div className="empty-state" data-testid={testId}>
      <div className="empty-state__icon" data-testid={`${testId}-icon`}>
        <Icon size={22} strokeWidth={1.6} />
      </div>
      <div className="empty-state__content">
        <h3 className="empty-state__title" data-testid={`${testId}-title`}>{title}</h3>
        <p className="empty-state__description" data-testid={`${testId}-description`}>{description}</p>
      </div>
      {actionLabel && onAction ? (
        <button className="ui-button ui-button--secondary" onClick={onAction} data-testid={`${testId}-action-button`}>
          {actionLabel}
        </button>
      ) : null}
    </div>
  )
}