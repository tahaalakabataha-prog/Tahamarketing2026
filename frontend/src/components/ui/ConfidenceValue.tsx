/**
 * Unified confidence renderer.
 * Consistent tone-mapping across every page:
 *   >= 75 → high (green)
 *   >= 55 → mid  (amber)
 *   <  55 → low  (red)
 */
export function ConfidenceValue({
  value,
  testId,
}: {
  value: number | null | undefined
  testId?: string
}) {
  const rounded = typeof value === 'number' && !Number.isNaN(value) ? Math.round(value) : null
  const level = rounded === null ? 'low' : rounded >= 75 ? 'high' : rounded >= 55 ? 'mid' : 'low'
  return (
    <span className="confidence-value" data-testid={testId}>
      <span className={`confidence-dot confidence-dot--${level}`} aria-hidden />
      <strong>{rounded === null ? '—' : `${rounded}%`}</strong>
    </span>
  )
}
