import {
  Bot,
  BrainCircuit,
  Cpu,
  Database,
  LayoutDashboard,
  Lightbulb,
  Settings,
  Sparkles,
  Users,
  Workflow,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export type AppRoute = {
  path: string
  name: string
  icon: LucideIcon
  description: string
}

export const appRoutes: AppRoute[] = [
  { path: '/', name: 'AI Workspace', icon: Bot, description: 'نقطة البداية الرئيسية لجميع العمليات.' },
  { path: '/dashboard', name: 'Dashboard', icon: LayoutDashboard, description: 'ماذا أفعل الآن؟ وحالة المنصة.' },
  { path: '/customer-intelligence', name: 'Customer Intelligence', icon: Users, description: 'تحليل العملاء والفرص.' },
  { path: '/market-intelligence', name: 'Market Intelligence', icon: BrainCircuit, description: 'فهم السوق والمنافسة والمواسم.' },
  { path: '/recommendations', name: 'Recommendations', icon: Lightbulb, description: 'توصيات تشغيلية موحدة.' },
  { path: '/processes', name: 'Business Processes', icon: Workflow, description: 'العمليات التجارية متعددة القدرات.' },
  { path: '/knowledge', name: 'Knowledge', icon: Database, description: 'مصادر المعرفة والفهارس.' },
  { path: '/providers', name: 'AI Providers', icon: Cpu, description: 'إدارة مزودي الذكاء الاصطناعي.' },
  { path: '/settings', name: 'Settings', icon: Settings, description: 'إعدادات المنصة الأساسية.' },
]

export const primaryQuickActions = [
  { title: 'ابدأ من مساحة العمل', path: '/', icon: Sparkles },
  { title: 'شغّل خطة نمو موحدة', path: '/recommendations', icon: Lightbulb },
  { title: 'تحليل عميل جديد', path: '/customer-intelligence', icon: Users },
  { title: 'تحليل السوق الحالي', path: '/market-intelligence', icon: BrainCircuit },
]