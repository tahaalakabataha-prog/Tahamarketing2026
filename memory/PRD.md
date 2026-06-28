# PRD

## Original Problem Statement
قم ببناء النواة الأساسية للنظام (Core Intelligence Engine) التي ستربط جميع ملفات المعرفة الحالية معًا، باستخدام ملفات المعرفة الموجودة فقط كمصدر للحقيقة، وإنشاء طبقة Services ومحرك موحد يعمل كأساس لجميع المحركات الحالية والمستقبلية، مع التركيز على Backend فقط.

## Architecture Decisions
- اعتماد مجلد /app/knowledge كمصدر الحقيقة الوحيد.
- فصل النظام إلى: KnowledgeService لقراءة المعرفة، EngineRegistry لتعريف المحركات وربط تبعياتها، IntelligenceRouter لتحديد الملفات والمحركات المطلوبة، CoreIntelligenceEngine لتجميع النتيجة النهائية.
- بناء API بسيطة للاستعلام عن النواة واستعراض الكتالوج.
- تصميم قابل للتوسع عبر التسجيل الآلي للمحركات من ملفات knowledge/brains و knowledge/engines.

## Implemented
- إنشاء طبقة قراءة واستخراج وبحث داخل ملفات المعرفة markdown.
- إنشاء سجل موحد للمحركات الحالية: company, customer, market, sales, content, video، إضافة إلى المحركات المكتشفة من ملفات المعرفة.
- إنشاء Router يختار المحركات والملفات بناءً على الطلب والكلمات الدلالية والتبعيات.
- إنشاء Core Intelligence Engine يعيد Bundles منظمة لكل محرك مع المقاطع المعرفية المطابقة.
- إنشاء API endpoints: /api/health و /api/core-intelligence/catalog و /api/core-intelligence/query.

## Prioritized Backlog
### P0
- ربط Executive و Production في منطق التوجيه الدلالي بصورة أغنى.
- إضافة محلل استعلامات أكثر دقة للطلبات المركبة.
- توحيد مخرجات كل محرك في صيغ أعمال قابلة للاستهلاك من الخدمات القادمة.

### P1
- إضافة طبقة use-cases متخصصة (content planning, offer building, customer profiling).
- إضافة caching وفهرسة أدق للمقاطع.
- إضافة اختبارات وحدة للنواة.

### P2
- إضافة LLM orchestration لاحقًا فوق نفس النواة دون المساس بمصدر الحقيقة.
- إضافة تقييم ثقة للمخرجات وتتبع مصدر كل توصية.

## Next Tasks
- بناء خدمات تطبيقية فوق النواة: Customer Intelligence Service, Market Intelligence Service, Content Planning Service.
- إضافة endpoints متخصصة تستخدم نفس Core Intelligence Engine بدل منطق منفصل.
- تجهيز طبقة orchestration للمراحل اللاحقة في النظام.


## Update: AI Settings Backend Module
- Added provider-management backend APIs for listing, creating, updating, deleting, enabling/disabling, reprioritizing, validating, default selection, routing-plan inspection, and connection-readiness testing.
- Added structured provider validation/result models for future UI consumption.
- ProviderManager now exposes validation and connection-readiness logic for the future AI Settings UI.
- Current provider storage remains in-memory by design for this phase.


## Update: Market Intelligence Package
- Added operational MarketIntelligenceService over CoreIntelligenceEngine + ReasoningEngine.
- Added MarketAnalysisWorkflow and five backend market APIs: analyze, opportunities, competitors, seasonality, pricing.
- Updated orchestrator dispatcher to prioritize explicit operation/api matches to prevent cross-service misrouting.
- Market package now returns summary, opportunities, threats, seasonality insights, pricing recommendations, recommended decision, confidence, alternatives, and evidence fields.


## Update: Recommendation Intelligence Package
- Added RecommendationService and RecommendationWorkflow to unify customer + market + company knowledge into operational recommendations.
- Added five recommendation APIs: generate, services, campaign, pricing, next-actions.
- Recommendation outputs now include services, campaign, pricing strategy, communication style, next actions, priority score, confidence score, evidence, and alternatives.
- Customer and Market services are now reusable dependency layers for higher-order recommendation capabilities.


## Update: Task Intelligence Package
- Added task_intelligence layer for intent detection, task classification, capability mapping, and execution plan generation.
- MarketingOrchestrator now builds an execution plan from capabilities before dispatching services.
- Planning now depends on capability registry + dependencies rather than API path names as the primary execution model.
- This enables future capabilities (sales/content/video/etc.) to be added by registration instead of orchestrator rewrites.


## Update: Business Process Engine
- Added business_process layer with registry, builder, executor, context, and process models.
- Task Intelligence can now select a business process when an execution plan requires multiple capabilities.
- MarketingOrchestrator now executes ordered business processes capability-by-capability and stores process state in shared context.
- New processes can be added by registry registration without changing the orchestrator engine.


## Update: Product Foundation Frontend Shell
- Created a new React + TypeScript Vite frontend shell in /app/frontend with dark-mode design system, reusable components, sidebar navigation, header, breadcrumbs, and notifications area.
- Added routable pages: Dashboard, AI Workspace, Customer Intelligence, Market Intelligence, Recommendations, Business Processes, Knowledge, AI Providers, Settings.
- Connected pages to existing backend APIs where available; Business Processes page currently uses MOCKED structured data because no listing API exists yet.
- Added supervisor-compatible frontend start script and verified local build/navigation flows.
