import {
  Bot,
  BrainCircuit,
  Cpu,
  Database,
  FolderKanban,
  Lightbulb,
  LayoutPanelTop,
  Sparkles,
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

export const appRoutes: AppRoute[] = [
  { path: '/', name: 'مساحة العمل', icon: Bot, description: 'نقطة البداية الرئيسية لجميع العمليات.' },
  {
    path: '/intelligence',
    name: 'الذكاء التجاري',
    icon: BrainCircuit,
    description: 'تحليل العميل والسوق والنمو في منطقة موحدة.',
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
    description: 'تشغيل العمليات وإدارة المعرفة من مكان واحد.',
    children: [
      { path: '/operations/knowledge', name: 'إدارة المعرفة' },
      { path: '/operations/processes', name: 'إجراءات العمل' },
    ],
  },
  {
    path: '/control-center',
    name: 'مركز التحكم',
    icon: LayoutPanelTop,
    description: 'إدارة النظام والمزودات والإعدادات.',
    children: [
      { path: '/control-center/overview', name: 'نظرة عامة' },
      { path: '/control-center/ai-providers', name: 'مزودو الذكاء' },
    ],
  },
]

export const primaryQuickActions = [
  { title: 'ابدأ من مساحة العمل', path: '/', icon: Sparkles },
  { title: 'شغّل خطة نمو موحدة', path: '/intelligence/growth', icon: Lightbulb },
  { title: 'تحليل عميل جديد', path: '/intelligence/customers', icon: Users },
  { title: 'تحليل السوق الحالي', path: '/intelligence/market', icon: BrainCircuit },
  { title: 'افتح مركز التحكم', path: '/control-center/overview', icon: Cpu },
]