export function SkeletonBlock({ className = '', testId }: { className?: string; testId: string }) {
  return <div className={`skeleton-block ${className}`.trim()} data-testid={testId} />
}