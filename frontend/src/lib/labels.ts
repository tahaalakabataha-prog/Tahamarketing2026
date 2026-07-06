/**
 * Single source of truth for translating machine-facing enum-like strings
 * (from the backend pipeline) into user-facing Arabic labels.
 *
 * Consumed anywhere raw keys would otherwise leak into the UI:
 *  - Workspace primary_intent / task_type
 *  - Business process state pills
 *  - Execution status labels
 */

export const intentLabels: Record<string, string> = {
  growth_execute: 'خطة نمو موحّدة',
  customer_analyze: 'تحليل عميل',
  market_analyze: 'تحليل سوق',
  recommendation_generate: 'توليد توصية',
  recommendation_services: 'توصية خدمات',
  recommendation_campaign: 'توصية حملة',
  recommendation_pricing: 'توصية تسعير',
  recommendation_next_actions: 'الخطوات التالية',
}

export function formatIntent(value?: string | null): string {
  if (!value) return '—'
  return intentLabels[value] ?? value
}

export const processStateLabels: Record<string, string> = {
  idle: 'بانتظار البدء',
  running: 'قيد التشغيل',
  completed: 'اكتملت',
  failed: 'فشلت',
}

export type ProcessStateTone = 'active' | 'pending' | 'error' | 'muted'

export function processStateTone(state?: string | null): ProcessStateTone {
  if (state === 'completed') return 'active'
  if (state === 'failed') return 'error'
  if (state === 'running') return 'pending'
  return 'muted'
}

export function formatProcessState(state?: string | null): string {
  if (!state) return processStateLabels.idle
  return processStateLabels[state] ?? state
}
