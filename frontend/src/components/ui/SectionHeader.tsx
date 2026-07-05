import type { ReactNode } from 'react'

export function SectionHeader({ eyebrow, title, description, action, testId }: { eyebrow?: string; title: string; description?: string; action?: ReactNode; testId: string }) {
  return (
    <div className="section-header" data-testid={testId}>
      <div>
        {eyebrow ? <p className="eyebrow" data-testid={`${testId}-eyebrow`}>{eyebrow}</p> : null}
        <h3 className="section-header__title" data-testid={`${testId}-title`}>{title}</h3>
        {description ? <p className="section-header__description" data-testid={`${testId}-description`}>{description}</p> : null}
      </div>
      {action ? <div data-testid={`${testId}-action`}>{action}</div> : null}
    </div>
  )
}