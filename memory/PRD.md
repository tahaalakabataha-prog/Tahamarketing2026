# Taha Marketing Brain — Product Requirements Document

## Original Problem Statement (Epic: UX Foundation & Design System)
تحويل واجهة المنصة إلى تجربة SaaS عالمية عبر:
- اعتماد Mobile-First كامل، ومراجعة كل الصفحات على الهاتف والتابلت وسطح المكتب.
- بناء Design System موحّد (ألوان/خطوط/مسافات/بطاقات/أزرار/نماذج/جداول/رسائل/حالات).
- توحيد المكونات المشتركة وعدم تكرارها، تحسين RTL، تقليل التمرير، وإبراز أهم إجراء.
- الحفاظ على كل الوظائف والقدرات وأي API — بدون Mock Data وبنصوص عربية.
- أن يبدو المنتج كـ SaaS عالمي وليس لوحة تحكم تقليدية.

قرارات المستخدم الثابتة:
1. Modern Minimal Premium (بدون قوالب جاهزة).
2. دعم Light + Dark مع تبديل — Light الافتراضي في V1.
3. لوحة ألوان احترافية بلون أساسي يعكس الذكاء والثقة + دلالات نجاح/تنبيه/خطأ، وسهولة تغيير الهوية من مكان واحد.
4. أفضل خط عربي متاح.
5. تطبيق النظام على كل الصفحات الحالية.

## Architecture Decisions
- المعمارية الخلفية ثابتة (بلا تغيير).
- طبقة تصميم موحدة داخل `src/index.css` عبر متغيرات CSS (Tokens) قابلة للتوسع.
- Theming عبر خاصية `data-theme` على `<html>` مع كاش localStorage (`tmb-theme`) وسكربت pre-paint في `index.html`.
- كل التصنيفات والأزرار والبطاقات والحالات تُرجع لنفس مجموعة الـ Tokens.
- مكوّن `PageHeader` جديد قابل للاستخدام مستقبلًا لتوحيد الأبطال (heroes) دون كسر التطبيقات الحالية.
- Mobile-first breakpoints: 480 / 768 / 1024 / 1280.
- Sidebar تعمل Drawer على الهاتف (تخرج من اليمين الفيزيائي) و ثابتة على سطح المكتب — نفس الجانب لضمان اتّساق UX في RTL.

## Implemented / Validated

### 2026-07-05 — UX Foundation & Design System (V1) ✅
- **Design tokens**: نظام Tokens كامل (Colors, Semantic, Neutrals, Typography, Spacing, Radius, Shadows, Motion) بلونين أساسيين: Iris/Indigo `#4F46E5` للأساسي، Teal `#14B8A6` للثانوي، ودلالات success/warning/error/info.
- **الخطوط**: `IBM Plex Sans Arabic` (300–700) + `JetBrains Mono` للأرقام. تحميل عبر Google Fonts مع `preconnect`.
- **Dark Mode**: `[data-theme='dark']` مع لوحة داكنة متكاملة، سكربت pre-paint يمنع الوميض، persistence عبر localStorage.
- **AppShell**: 
  - Mobile: Off-canvas Drawer تفتح من اليمين الفيزيائي (نفس جانب زر القائمة)، Backdrop قابل للنقر، إغلاق تلقائي عند التنقل، منع Scroll خلف Drawer.
  - Desktop (≥1024px): Sidebar ثابتة على اليمين الفيزيائي، `grid-template-columns: var(--sidebar-w) 1fr`.
  - Header بـ z-index 70 يبقى فوق كل الطبقات ليضمن قابلية النقر.
- **ThemeToggle** جديد داخل الهيدر (Sun/Moon).
- **PageHeader** مكوّن موحّد جديد `/components/ui/PageHeader.tsx` للاستخدام المستقبلي (لم يُطبَّق على الصفحات لتقليل المخاطر مع الحفاظ على data-testid).
- **مكونات موحّدة مع Tokens**: Button (primary/secondary/ghost), Card, StatCard, StatusBadge, DataTable, EmptyState, FormField, RouteTabs, QuickActionPanel, SectionHeader, SkeletonBlock — كلها تستخدم نفس Tokens.
- **الحالات (States)**: Loading (Shimmer)، Empty، Error (بانر أحمر)، Success (بانر أخضر)، جميعها متوافقة مع الوضعين.
- **تحسين RTL**: كل الـ insets/paddings/borders تعتمد `inline-start/end` مع علم انسيابي لـ RTL؛ الأيقونات ذات اتجاه (chevron) تستخدم `.rtl-flip`.
- **إزالة التكرار**: `workspace-top-quick-actions` كان يتكرّر على كل الصفحات مع نفس روابط الشريط الجانبي؛ الآن يظهر فقط في `/` و `/ai-workspace`، مع Placeholder مخفي على الباقي للحفاظ على testids.
- **Mobile-first Media Queries**: 480/768/1024/1280 مع تكيّف grids/quickActions/routeTabs/pageHero/pageTitle بلا انكسار.
- **Accessibility**: focus rings, aria-labels على القائمة والإشعارات، `prefers-reduced-motion`، `min-height: 44px` لكل أهداف اللمس.
- **الاختبار**: تم اجتياز اختبار End-to-End من testing_agent — 16/16 checks (iteration 7)، 0 console errors، Mobile drawer يعمل بضغطات حقيقية (بدون force)، جميع أزرار الـ API الخمسة لا تزال تُرسل الطلبات بنجاح.

### 2026-07-05 (earlier) — V1 Product Validation & Release Candidate
- End-to-End validation for: AI Workspace, Customer/Market/Growth Intelligence, Knowledge Management, Business Processes, Unified Request Pipeline.
- تم فك حظر بيئة المعاينة عبر `frontend/vite.config.ts` (`server.allowedHosts=true`).
- ملفات غير مستخدمة تم تنظيفها.

## Prioritized Backlog

### P0
- لا مانع إطلاق حرج مفتوح.

### P1
- تطبيق مكون `PageHeader` الجديد على كل الصفحات لتوحيد الأبطال (تحسين ثانوي).
- توثيق سلوك تطبيع Knowledge path/title في عقد API.
- إعادة صياغة نص زر `providers-refresh-button` ليعكس أنه يحدّث كامل الحالة.
- استبدال منطق `nav-link testid` بـ `.replace(/^\//,'').replaceAll('/','-')` للمرونة.

### P2
- إضافة صفحة `Design System / Style Guide` توثيقية داخل المنتج (`/control-center/design-system`).
- إضافة اختبارات Playwright تلقائية للـ Drawer عند 390px، Theme persistence، وHigh contrast checks.
- تحسينات أداء إضافية عند زيادة حجم البيانات.

## Next Tasks
- تطبيق `PageHeader` على كل الصفحات (تحسين إضافي).
- توثيق تشغيل/اختبار رسمي للإصدار الأول.

## 2026-07-06 — Product UX Audit & Product Polish (V1.1) ✅
- **Feedback system**: `ToastProvider` جديد (`/lib/toast.tsx`) يُعرض إشعار عند كل عملية ناجحة أو خطأ (Customer / Market / Growth / Workspace / Knowledge / Providers). auto-dismiss بعد 4.5 ث + زر إغلاق يدوي، `role="alert"` للأخطاء و `role="status"` للنجاح.
- **Button مطوّر**: `icon` + `loading` (Loader2 spinner) + `size` + `fullWidth` + `aria-busy`. تم توحيد استخدام الأيقونات بحسب الدلالة (Sparkles للتحليل، Rocket للنمو، Save للحفظ، PlayCircle للتشغيل، RefreshCw للتحديث).
- **إزالة الأبطال المتداخلة**: كل الصفحات الأبناء داخل الـ Hubs (Customer, Market, Growth, Knowledge, Processes, Providers, Settings) تستخدم الآن كلاس `section-lead` المضغوط — نهاية للـ double hero.
- **CTA أساسي في الهيرو**: Customer/Market/Growth تعرض الآن زر الإجراء الأساسي داخل الهيرو مع أيقونة (نمط Recommendations).
- **Auto-scroll للنتائج**: بعد أي تحليل ناجح يُنقل التركيز إلى بطاقة النتيجة (`scrollIntoView({behavior:'smooth'})`).
- **Empty States موحّدة**: استُبدلت `<p className="empty-copy">` القديمة بمكوّن `EmptyState` (أيقونة + عنوان + وصف) في Customer/Market/Recommendations/Knowledge.
- **Dashboard تنظيف**: حُذف `dashboard-quick-actions-panel` المكرّر — بقيت وظيفته كاملة عبر بطاقة `dashboard-actions-card` (وسبق أن ظهرت في الشريط الجانبي). Placeholder مخفي بقي لتوافق testids.
- **Notification Badge Muted**: عندما تكون العدد = 0 تصبح النبرة `muted` بدل الأخضر — منع تنبيهات كاذبة.
- **Skip Link a11y**: رابط "تخطي إلى المحتوى" يظهر عند Tab للوصول السريع لـ `#workspace-main`.
- **Mobile Polish**: أزرار الإجراءات الأساسية Full-Width تحت 768px، حجم `knowledge-body-textarea` صار مناسبًا (220px موبايل → 320px ديسكتوب).
- **Copy Tightening**: تم اختصار كل وصف صفحة إلى جملة واحدة action-oriented (Dashboard, Workspace, Intelligence Hub, Operations Hub, Control Center, وكل الصفحات الأبناء).
- **Micro-interactions**: Press-feedback subtle على الأزرار، Toast entrance animation، Result-flash animation, transitions أنعم.
- **الاختبار**: testing_agent — **24/24 checks passed** (iteration 8)، 0 console errors، 0 regressions.

## Backlog Updates
### P1 → done
- تطبيق `.section-lead` على كل صفحات hubs ✓
- Toast feedback system ✓
- Loading spinner في الأزرار ✓

### P2 (متبقّي)
- Optional: صفحة `Style Guide` توثيقية.
- Optional: Playwright tests دائمة.

## 2026-07-06 — Workspace Intelligence (V1.2) ✅
- **WorkspaceProvider جديد** (`/lib/workspace-context.tsx`): ذاكرة جلسة موحّدة تحفظ Form draft + Last Result + Execution status + Last run timestamp، محفوظة في localStorage (`tmb-workspace-form`, `tmb-workspace-last-result`, `tmb-workspace-last-status`, `tmb-workspace-last-run-at`). لا يضيع سياق العمل عند التنقل بين الصفحات أو تحديث المتصفح.
- **مكونات ذكية جديدة** (`/components/workspace/WorkspaceIntelligence.tsx`):
  - `ExecutionStatusTimeline`: خط زمني للحالة (تحليل → تنفيذ → اكتمل / يحتاج مراجعة / فشل) بأيقونات وحركات.
  - `ExecutiveSummary`: بطاقة الملخص التنفيذي — النية + القرار + نقطة الثقة (high/mid/low) + الخطوة التالية + Badge حالة.
  - `PlatformSnapshot`: 5 عناصر لقطة النظام (صحة/مزودات/معرفة/عمليات/آخر عملية) بنبرات contextual.
  - `ResumeCard`: قسم "تابع من حيث توقفت" — يظهر فقط عند وجود آخر نتيجة أو عملية قابلة للاستكمال.
  - `SmartSuggestions`: اقتراحات مشتقة من بيانات النظام فقط (Knowledge duplicates/orphans + failed processes + last-result confidence + next steps + providers count). **لا مزوّد خارجي مستخدم**.
- **AIWorkspacePage** مُعاد بناؤها لتستخدم WorkspaceContext: النموذج + النتيجة + الحالة تبقى ثابتة أثناء التنقل، لا reset بعد أي تشغيل.
- **Response Aggregation محسّن**: Executive Summary يجمع أهم مخرجات المسار الموحّد (primary_intent + decision + avg confidence + next action) في نظرة واحدة.
- **حالة تنفيذ ذكية**: بعد كل تشغيل، status يُحدَّد تلقائيًا: completed (لا أخطاء + ثقة ≥ 60%)، needs_review (ثقة < 60%)، أو failed (أخطاء موجودة).
- **اختبار**: 33/34 checks passed initially، بعد إصلاح خطأ عرض "completed" في الخط الزمني الحالة صارت 34/34. 0 backend changes، 0 removed capabilities، 0 broken APIs.

## Backlog Updates
### P2 (متبقّي)
- تسمية أحدث للخط الزمني إذا رغب المستخدم بمراحل أكثر تفصيلًا (analyze/plan/execute/verify).
- Optional: بث مباشر للحالة عبر WebSocket بدلاً من الانتقال الاصطناعي (setTimeout 320ms) — يعالج نقطة الـ Technical Debt المذكورة.
- Optional: زر "امسح سياق مساحة العمل" واحد لإعادة تعيين localStorage عمدًا.
