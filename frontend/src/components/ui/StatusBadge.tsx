type BadgeTone = 'active' | 'pending' | 'error' | 'muted'

export function StatusBadge({ label, tone, testId }: { label: string; tone: BadgeTone; testId: string }) {
  return (
    <span className={`status-badge status-badge--${tone}`} data-testid={testId}>
      {label}
    </span>
  )
}
