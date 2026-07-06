/**
 * Central Arabic UI vocabulary.
 *
 * NOTE: This module intentionally contains ONLY strings that are actually
 * consumed by pages/components. Unused labels/messages were pruned during
 * the V1 architecture audit (Epic: Platform Architecture Audit &
 * Consolidation). If you introduce a new user-facing string that appears
 * in more than one place, add it here rather than hard-coding it.
 */
export const uiTerminology = {
  pages: {
    workspace: 'مساحة العمل',
    dashboard: 'لوحة المتابعة',
    intelligence: 'الذكاء التجاري',
    operationsAndKnowledge: 'العمليات والمعرفة',
    controlCenter: 'مركز التحكم',
    overview: 'نظرة عامة',
    aiProviders: 'مزودو الذكاء',
  },
  common: {
    loading: 'جارٍ التحميل...',
    running: 'جارٍ التشغيل...',
    unknown: 'غير معروف',
  },
  messages: {
    loadProvidersFailed: 'تعذر تحميل المزودات.',
    runTaskFailed: 'تعذر تشغيل المهمة.',
  },
} as const
