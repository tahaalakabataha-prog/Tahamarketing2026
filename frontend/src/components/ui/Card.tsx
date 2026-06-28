import type { PropsWithChildren, ReactNode } from 'react'

type CardProps = PropsWithChildren<{
  title?: string
  subtitle?: string
  action?: ReactNode
  testId: string
  className?: string
}>

export function Card({ title, subtitle, action, children, testId, className = '' }: CardProps) {
  return (
    <section className={`ui-card ${className}`.trim()} data-testid={testId}>
      {(title || subtitle || action) && (
        <div className="ui-card__header">
          <div>
            {title ? <h3 className="ui-card__title" data-testid={`${testId}-title`}>{title}</h3> : null}
            {subtitle ? <p className="ui-card__subtitle" data-testid={`${testId}-subtitle`}>{subtitle}</p> : null}
          </div>
          {action ? <div data-testid={`${testId}-action`}>{action}</div> : null}
        </div>
      )}
      {children}
    </section>
  )
}