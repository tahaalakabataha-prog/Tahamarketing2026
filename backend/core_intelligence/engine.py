from pathlib import Path
from uuid import uuid4

from .knowledge_service import KnowledgeService
from .models import EngineBundle, IntelligenceRequest, IntelligenceResponse, KnowledgeSectionMatch
from .registry import EngineRegistry
from .router import IntelligenceRouter


class CoreIntelligenceEngine:
    def __init__(self, app_root: Path):
        self.knowledge_service = KnowledgeService(app_root)
        self.registry = EngineRegistry(self.knowledge_service)
        self.router = IntelligenceRouter(self.registry)

    def handle(self, request: IntelligenceRequest) -> IntelligenceResponse:
        routing = self.router.route(request.objective, request.requested_engines)
        bundles = []
        for engine_id in routing.selected_engines:
            engine = self.registry.get(engine_id)
            if not engine:
                continue
            matched_sections = self.knowledge_service.search_sections(
                query=self._build_search_query(request, engine_id),
                file_paths=engine.knowledge_files,
                limit=max(3, min(request.max_sections, 6)),
            )
            bundles.append(
                EngineBundle(
                    engine_id=engine.engine_id,
                    category=engine.category,
                    title=engine.title,
                    source_file=engine.source_file,
                    dependencies=engine.dependencies,
                    knowledge_files=engine.knowledge_files,
                    routing_score=self._calculate_routing_score(request, engine),
                    routing_reason=self._explain_bundle_reason(request, engine),
                    matched_sections=[KnowledgeSectionMatch(**section) for section in matched_sections],
                )
            )

        shared_matches = self.knowledge_service.search_sections(
            query=self._build_search_query(request),
            file_paths=routing.selected_knowledge_files,
            limit=request.max_sections,
        )

        return IntelligenceResponse(
            request_id=str(uuid4()),
            routing=routing,
            bundles=bundles,
            shared_matches=[KnowledgeSectionMatch(**section) for section in shared_matches],
        )

    def catalog(self) -> dict:
        return {
            "engines": [
                {
                    "engine_id": engine.engine_id,
                    "title": engine.title,
                    "category": engine.category,
                    "source_file": engine.source_file,
                    "dependencies": engine.dependencies,
                    "knowledge_files": engine.knowledge_files,
                }
                for engine in self.registry.list_engines()
            ],
            "knowledge_files": self.knowledge_service.list_markdown_files(),
        }

    def refresh_knowledge(self) -> None:
        self.knowledge_service.refresh_index()
        self.registry = EngineRegistry(self.knowledge_service)
        self.router = IntelligenceRouter(self.registry)

    def _build_search_query(self, request: IntelligenceRequest, engine_id: str | None = None) -> str:
        context_text = " ".join(f"{key} {value}" for key, value in request.context.items())
        engine_text = engine_id or ""
        return f"{request.objective} {context_text} {engine_text}".strip()

    def _calculate_routing_score(self, request: IntelligenceRequest, engine) -> int:
        score = 10
        objective = self._build_search_query(request).lower()
        for keyword in engine.keywords:
            if keyword.lower() in objective:
                score += 15
        if engine.engine_id in [self.registry.resolve_alias(item) for item in request.requested_engines]:
            score += 100
        score += len(engine.dependencies) * 2
        return score

    def _explain_bundle_reason(self, request: IntelligenceRequest, engine) -> list[str]:
        reasons = []
        objective = self._build_search_query(request).lower()
        for keyword in engine.keywords:
            if keyword.lower() in objective:
                reasons.append(f"الطلب يتقاطع مع نطاق {keyword}")
        if not reasons and engine.dependencies:
            reasons.append("تم تضمينه لدعم محركات أعلى في السلسلة")
        if not reasons:
            reasons.append("تم اختياره كبوابة معرفة أساسية")
        return reasons
