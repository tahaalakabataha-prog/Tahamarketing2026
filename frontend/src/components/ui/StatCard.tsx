import type { LucideIcon } from 'lucide-react'

export function StatCard({
  icon: Icon,
  label,
  value,
  tone = 'default',
  testId,
}: {
  icon: LucideIcon
  label: string
  value: string | number
  tone?: 'default' | 'accent'
  testId: string
}) {
  return (
    <article className={`stat-card stat-card--${tone}`} data-testid={testId}>
      <div className="stat-card__icon" data-testid={`${testId}-icon`}>
        <Icon size={18} strokeWidth={1.5} />
      </div>
      <div>
        <p className="stat-card__label" data-testid={`${testId}-label`}>{label}</p>
        <strong className="stat-card__value" data-testid={`${testId}-value`}>{value}</strong>
      </div>
    </article>
  )
}