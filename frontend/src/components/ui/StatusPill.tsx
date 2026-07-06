/**
 * Compact label + value pill used in page hero status columns.
 * Extracted from AIWorkspacePage as a shared component after the audit
 * revealed it was duplicated across the local page and the (now removed)
 * PageHeader helper.
 */
export function StatusPill({
  label,
  value,
  testId,
}: {
  label: string
  value: string
  testId: string
}) {
  return (
    <div className="status-pill" data-testid={testId}>
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}
