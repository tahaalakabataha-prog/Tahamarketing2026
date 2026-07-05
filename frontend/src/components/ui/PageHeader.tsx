import type { ReactNode } from 'react'

type PageHeaderProps = {
  eyebrow?: string
  title: string
  description?: string
  status?: ReactNode
  actions?: ReactNode
  testId: string
}

/**
 * Unified page hero used across every screen.
 * Left column: eyebrow · title · description
 * Right column: optional status pills + primary action(s)
 */
export function PageHeader({ eyebrow, title, description, status, actions, testId }: PageHeaderProps) {
  return (
    <section className="page-hero" data-testid={testId}>
      <div>
        {eyebrow ? <p className="eyebrow" data-testid={`${testId}-eyebrow`}>{eyebrow}</p> : null}
        <h2 className="page-title" data-testid={`${testId}-title`}>{title}</h2>
        {description ? (
          <p className="page-description" data-testid={`${testId}-description`}>{description}</p>
        ) : null}
        {actions ? (
          <div className="button-row" data-testid={`${testId}-actions`}>{actions}</div>
        ) : null}
      </div>
      {status ? (
        <div className="hero-status" data-testid={`${testId}-status`}>{status}</div>
      ) : null}
    </section>
  )
}

export function StatusPill({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="status-pill" data-testid={testId}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}
