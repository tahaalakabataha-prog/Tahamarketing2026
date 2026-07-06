import {
  Bot,
  BrainCircuit,
  FolderKanban,
  Lightbulb,
  LayoutPanelTop,
  Users,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type AppRoute = {
  path: string
  name: string
  icon: LucideIcon
  description: string
  children?: Array<{ path: string; name: string }>
}

// Primary navigation — one short description per section (no double vocab).
export const appRoutes: AppRoute[] = [
  {
    path: '/',
    name: 'مساحة العمل',
    icon: Bot,
    description: 'نقطة البداية اليومية.',
  },
  {
    path: '/intelligence',
    name: 'الذكاء التجاري',
    icon: BrainCircuit,
    description: 'العميل · السوق · النمو.',
    children: [
      { path: '/intelligence/customers', name: 'ذكاء العملاء' },
      { path: '/intelligence/market', name: 'ذكاء السوق' },
      { path: '/intelligence/growth', name: 'النمو والتوصيات' },
    ],
  },
  {
    path: '/operations',
    name: 'العمليات والمعرفة',
    icon: FolderKanban,
    description: 'المعرفة · إجراءات العمل.',
    children: [
      { path: '/operations/knowledge', name: 'إدارة المعرفة' },
      { path: '/operations/processes', name: 'إجراءات العمل' },
    ],
  },
  {
    path: '/control-center',
    name: 'مركز التحكم',
    icon: LayoutPanelTop,
    description: 'النظام · المزودات.',
    children: [
      { path: '/control-center/overview', name: 'نظرة عامة' },
      { path: '/control-center/ai-providers', name: 'مزودو الذكاء' },
    ],
  },
]

// Trimmed to the 3 highest-value shortcuts. The remainder is reachable
// via the primary nav; extra chrome only adds noise.
export const primaryQuickActions = [
  { title: 'مساحة العمل', path: '/', icon: Bot },
  { title: 'خطة النمو', path: '/intelligence/growth', icon: Lightbulb },
  { title: 'ذكاء العملاء', path: '/intelligence/customers', icon: Users },
]
