/**
 * Reusable skeleton stack for loading result cards.
 * Standardizes the "waiting for the pipeline" look across pages that
 * previously showed only an empty state + a spinning submit button.
 */
import { SkeletonBlock } from './SkeletonBlock'

export function ResultSkeleton({ testId }: { testId: string }) {
  return (
    <div className="skeleton-stack" data-testid={testId}>
      <SkeletonBlock className="skeleton-block--lg" testId={`${testId}-1`} />
      <SkeletonBlock testId={`${testId}-2`} />
      <SkeletonBlock testId={`${testId}-3`} />
    </div>
  )
}
