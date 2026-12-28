from pathlib import Path
import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from ai.ai_gateway import AIGateway
from ai.ai_request import AIRequest
from ai.provider_capabilities import AICapability
from ai.provider_manager import ProviderManager
from ai.provider_models import (
    ProviderConnectionTestRequest,
    ProviderConnectionTestResult,
    ProviderPriorityUpdateRequest,
    ProviderRecord,
    ProviderSelectionResult,
    ProviderUpsertRequest,
    ProviderValidationResult,
)
from business_process.process_models import ProcessStateView
from business_process.process_state_repository import (
    InMemoryProcessStateRepository,
    ProcessStateRepository,
)
from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.models import IntelligenceRequest, IntelligenceResponse
from knowledge_management.models import (
    KnowledgeArchiveRequest,
    KnowledgeCollectionResponse,
    KnowledgeDiagnosticsResponse,
    KnowledgeItem,
    KnowledgeSearchRequest,
    KnowledgeSystemSyncResponse,
    KnowledgeUpsertRequest,
)
from knowledge_management.service import KnowledgeManagementService
from knowledge_management.repository import SQLiteOverlayKnowledgeRepository, PostgresOverlayKnowledgeRepository
from orchestrator.orchestrator import MarketingOrchestrator
from services.customer_intelligence_service import CustomerAnalyzeRequest, CustomerAnalyzeResponse
from services.growth_models import (
    CampaignIntelligenceResponse,
    ContentIntelligenceResponse,
    GrowthExecuteResponse,
    GrowthRequest,
    SalesIntelligenceResponse,
)
from services.market_intelligence_service import MarketAnalyzeRequest, MarketAnalysisResponse
from services.recommendation_service import RecommendationRequest, RecommendationResponse
from task_engine import TaskEngine, default_task_registry
from task_engine.planner import TaskPlanner
from unified_workspace.models import UnifiedWorkspaceRequest, UnifiedWorkspaceResponse
from unified_workspace.pipeline import UnifiedRequestPipeline
from workflows.customer_acquisition_workflow import CustomerAcquisitionWorkflow
from workflows.growth_workflow import GrowthWorkflow
from workflows.market_analysis_workflow import MarketAnalysisWorkflow
from workflows.recommendation_workflow import RecommendationWorkflow

from ai_runtime import (
    ChatRequest as AIRuntimeChatRequest,
    ChatResponse as AIRuntimeChatResponse,
    ProviderHealthSnapshot,
    get_runtime as get_ai_runtime,
    list_models as ai_runtime_list_models,
)
from executive import (
    ApprovalStatus as ExecutiveApprovalStatus,
    ExecutiveRequest,
    ExecutiveResult,
    get_engine as get_executive_engine,
)
from brain_framework import (
    BrainPriorityTier,
    CollaborationRequest as BrainCollaborationRequest,
    get_manager as get_brain_manager,
)
from company_brain import (
    COMPANY_BRAIN_ID,
    default_brain as get_company_brain,
    register_company_brain,
)
from markdown_brain import (
    KNOWN_BRAINS,
    MarkdownDrivenBrain,
    default_registered_brains as get_markdown_driven_brains,
    is_registered as is_markdown_brain_registered,
    register_all_brains_from_directory as register_all_markdown_brains,
    register_brain_from_markdown,
)
from executive_orchestrator import (
    ExecutiveOrchestrator,
    OrchestrationRequest,
    default_orchestrator,
)


app = FastAPI(title="Taha Marketing Brain Core Intelligence API")

from security_auth import migrate_local_auth_to_postgres, bootstrap_admin, require_team_auth, first_admin_status, setup_first_admin, login as auth_login, create_user, list_users, set_user_active, revoke_session

@app.on_event("startup")
def _initialize_authentication() -> None:
    migrated = migrate_local_auth_to_postgres()
    if migrated:
        logging.getLogger(__name__).info("Migrated %d team accounts to durable storage", migrated)
    bootstrap_admin()

app.middleware("http")(require_team_auth)
# CORS must wrap authentication so browser preflight and auth errors carry CORS headers.
_cors_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Load environment (MONGO_URL, DB_NAME) BEFORE any component that needs them.
load_dotenv(Path(__file__).resolve().parent / ".env")

_logger = logging.getLogger("taha.marketing.brain")


def _build_process_state_repository() -> ProcessStateRepository:
    """
    Return a persistent Mongo-backed repository when MONGO_URL + DB_NAME are
    configured AND the server is reachable. Fall back to the in-memory
    implementation otherwise so that dev boots even without Mongo.
    """
    mongo_url = os.environ.get("MONGO_URL")
    db_name = os.environ.get("DB_NAME")
    if not mongo_url or not db_name:
        _logger.warning("MONGO_URL/DB_NAME not set — process state will be in-memory only.")
        return InMemoryProcessStateRepository()

    try:
        from business_process.mongo_process_state_repository import MongoProcessStateRepository

        repository = MongoProcessStateRepository(mongo_url=mongo_url, db_name=db_name)
        # Ping to fail fast if the server is unreachable.
        repository._client.admin.command("ping")  # noqa: SLF001 — intentional health probe
        _logger.info("Process state persistence enabled (Mongo db=%s).", db_name)
        return repository
    except Exception as error:  # pragma: no cover — defensive boot path
        _logger.warning("Mongo unreachable (%s) — falling back to in-memory repository.", error)
        return InMemoryProcessStateRepository()


engine = CoreIntelligenceEngine(Path(__file__).resolve().parent.parent)
provider_manager = ProviderManager()
ai_gateway = AIGateway(provider_manager=provider_manager)
process_state_repository = _build_process_state_repository()
# Shared V2 Task Engine — observes every unified pipeline run AND every
# orchestrator run in a single ledger. Fully internal; no API surface added.
task_engine = TaskEngine(registry=default_task_registry, planner=TaskPlanner(default_task_registry))
marketing_orchestrator = MarketingOrchestrator(
    engine,
    process_state_repository=process_state_repository,
    task_engine=task_engine,
)
_root = Path(__file__).resolve().parent.parent
_knowledge_database_url = os.getenv("SUPABASE_DATABASE_URL")
if _knowledge_database_url:
    knowledge_repository = PostgresOverlayKnowledgeRepository(_root, _knowledge_database_url)
else:
    knowledge_repository = SQLiteOverlayKnowledgeRepository(_root, Path(os.getenv("KNOWLEDGE_DB_PATH", os.getenv("AUTH_DB_PATH", str(Path(__file__).resolve().parent / "data" / "auth.sqlite3")))))
knowledge_management_service = KnowledgeManagementService(_root, engine, knowledge_repository)

@app.on_event("startup")
def _seed_curated_business_knowledge() -> None:
    from knowledge_management.business_seed import seed_business_knowledge
    added = seed_business_knowledge(knowledge_repository)
    _logger.warning("Curated business knowledge seed inserted %d records", added)


# Process-local startup result; readiness also performs a fresh database read.
_knowledge_probe_status = "not_configured" if not isinstance(knowledge_repository, PostgresOverlayKnowledgeRepository) else "pending"


@app.on_event("startup")
def _verify_supabase_knowledge_storage() -> None:
    """Verify committed write/read/delete on separate connections without retaining probe data."""
    global _knowledge_probe_status
    if not isinstance(knowledge_repository, PostgresOverlayKnowledgeRepository):
        return
    import uuid
    probe = "knowledge/.health-probe-" + uuid.uuid4().hex + ".md"
    expected = "supabase-storage-probe"
    failed = False
    try:
        knowledge_repository.write_text(probe, expected)
        if knowledge_repository.read_text(probe) != expected:
            raise RuntimeError("storage probe read mismatch")
    except Exception:
        failed = True
    finally:
        try:
            with knowledge_repository._connect() as db:
                db.execute("DELETE FROM public.marketing_knowledge_overlay WHERE path=%s", (probe,))
                if db.execute("SELECT 1 FROM public.marketing_knowledge_overlay WHERE path=%s", (probe,)).fetchone():
                    failed = True
        except Exception:
            failed = True
    _knowledge_probe_status = "failed" if failed else "passed"
    if failed:
        _logger.error("Supabase knowledge storage probe failed")
    else:
        _logger.warning("Supabase knowledge storage write/read/delete probe passed")

unified_request_pipeline = UnifiedRequestPipeline(marketing_orchestrator, task_engine=task_engine, knowledge_service=knowledge_management_service)
customer_acquisition_workflow = CustomerAcquisitionWorkflow(marketing_orchestrator)
market_analysis_workflow = MarketAnalysisWorkflow(marketing_orchestrator, "market_analysis", "/api/market/analyze", "market.analyze")
market_opportunities_workflow = MarketAnalysisWorkflow(marketing_orchestrator, "market_opportunities", "/api/market/opportunities", "market.opportunities")
market_competitors_workflow = MarketAnalysisWorkflow(marketing_orchestrator, "market_competitors", "/api/market/competitors", "market.competitors")
market_seasonality_workflow = MarketAnalysisWorkflow(marketing_orchestrator, "market_seasonality", "/api/market/seasonality", "market.seasonality")
market_pricing_workflow = MarketAnalysisWorkflow(marketing_orchestrator, "market_pricing", "/api/market/pricing", "market.pricing")
recommendation_generate_workflow = RecommendationWorkflow(marketing_orchestrator, "recommendations_generate", "/api/recommendations/generate", "recommendations.generate")
recommendation_services_workflow = RecommendationWorkflow(marketing_orchestrator, "recommendations_services", "/api/recommendations/services", "recommendations.services")
recommendation_campaign_workflow = RecommendationWorkflow(marketing_orchestrator, "recommendations_campaign", "/api/recommendations/campaign", "recommendations.campaign")
recommendation_pricing_workflow = RecommendationWorkflow(marketing_orchestrator, "recommendations_pricing", "/api/recommendations/pricing", "recommendations.pricing")
recommendation_next_actions_workflow = RecommendationWorkflow(marketing_orchestrator, "recommendations_next_actions", "/api/recommendations/next-actions", "recommendations.next_actions")
growth_workflow = GrowthWorkflow(marketing_orchestrator)


def _provider_http_exception(error: ValueError) -> HTTPException:
    message = str(error)
    status_code = 404 if "not found" in message.lower() else 400
    return HTTPException(status_code=status_code, detail=message)


@app.get("/api/auth/setup/status")
def auth_setup_status() -> dict:
    return first_admin_status()

@app.post("/api/auth/setup")
def auth_setup(payload: dict) -> dict:
    username, password, code = payload.get("username"), payload.get("password"), payload.get("code")
    if not all(isinstance(v, str) for v in (username, password, code)):
        raise HTTPException(status_code=400, detail="اسم المستخدم وكلمة المرور ورمز الإعداد مطلوبة")
    return setup_first_admin(username, password, code)

@app.post("/api/auth/login")
def auth_login_endpoint(payload: dict) -> dict:
    email, password = payload.get("username", payload.get("email")), payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        raise HTTPException(status_code=400, detail="البريد وكلمة المرور مطلوبان")
    return auth_login(email, password)

@app.post("/api/auth/logout")
def auth_logout_endpoint(request: Request) -> dict:
    revoke_session(request)
    return {"logged_out": True}

@app.get("/api/auth/me")
def auth_me(request: Request) -> dict:
    return request.state.user

@app.get("/api/users")
def users_list() -> list[dict]:
    return list_users()

@app.post("/api/users")
def users_create(payload: dict) -> dict:
    for key in ("email", "name", "password"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise HTTPException(status_code=400, detail=f"{key} مطلوب")
    return create_user(payload["email"], payload["name"], payload["password"], payload.get("role", "marketer"))

@app.patch("/api/users/{user_id}/active")
def users_set_active(user_id: int, payload: dict, request: Request) -> dict:
    if user_id == request.state.user["id"] and payload.get("active") is False:
        raise HTTPException(status_code=400, detail="لا يمكنك تعطيل حسابك الحالي")
    set_user_active(user_id, bool(payload.get("active")))
    return {"updated": True}

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "core-intelligence-engine"}


@app.get("/api/ready")
def readiness() -> JSONResponse:
    """Read-only operational readiness; never return database URLs or driver errors."""
    storage = _knowledge_probe_status
    if isinstance(knowledge_repository, PostgresOverlayKnowledgeRepository):
        try:
            with knowledge_repository._connect() as db:
                db.execute("SELECT 1 FROM public.marketing_knowledge_overlay LIMIT 1")
        except Exception:
            storage = "failed"
    ready = storage == "passed"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready",
                 "knowledge_storage": "postgres" if isinstance(knowledge_repository, PostgresOverlayKnowledgeRepository) else "sqlite",
                 "storage_probe": storage},
    )


@app.get("/api/core-intelligence/catalog")
def catalog() -> dict:
    return engine.catalog()


@app.get("/api/business-processes", response_model=list[ProcessStateView])
def list_business_processes() -> list[ProcessStateView]:
    return marketing_orchestrator.list_process_states()


@app.get("/api/business-processes/overview")
def business_process_overview() -> dict:
    return marketing_orchestrator.process_overview()


@app.get("/api/knowledge/items", response_model=KnowledgeCollectionResponse)
def list_knowledge_items() -> KnowledgeCollectionResponse:
    return knowledge_management_service.list_items()


@app.post("/api/knowledge/search", response_model=KnowledgeCollectionResponse)
def search_knowledge_items(payload: KnowledgeSearchRequest) -> KnowledgeCollectionResponse:
    return knowledge_management_service.search_items(payload)


@app.get("/api/knowledge/items/{item_id}", response_model=KnowledgeItem)
def get_knowledge_item(item_id: str) -> KnowledgeItem:
    try:
        return knowledge_management_service.get_item(item_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/knowledge/items", response_model=KnowledgeItem)
def create_knowledge_item(payload: KnowledgeUpsertRequest) -> KnowledgeItem:
    try:
        item = knowledge_management_service.create_item(payload)
        engine.refresh_knowledge()
        return item
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.put("/api/knowledge/items/{item_id}", response_model=KnowledgeItem)
def update_knowledge_item(item_id: str, payload: KnowledgeUpsertRequest) -> KnowledgeItem:
    try:
        item = knowledge_management_service.update_item(item_id, payload)
        engine.refresh_knowledge()
        return item
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/knowledge/items/{item_id}/archive", response_model=KnowledgeItem)
def archive_knowledge_item(item_id: str, payload: KnowledgeArchiveRequest) -> KnowledgeItem:
    try:
        item = knowledge_management_service.archive_item(item_id, payload)
        engine.refresh_knowledge()
        return item
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.delete("/api/knowledge/items/{item_id}")
def delete_knowledge_item(item_id: str) -> dict:
    try:
        result = knowledge_management_service.delete_item(item_id)
        engine.refresh_knowledge()
        return result
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/knowledge/diagnostics", response_model=KnowledgeDiagnosticsResponse)
def knowledge_diagnostics() -> KnowledgeDiagnosticsResponse:
    return knowledge_management_service.diagnostics()


@app.get("/api/knowledge/system-sync", response_model=KnowledgeSystemSyncResponse)
def knowledge_system_sync() -> KnowledgeSystemSyncResponse:
    return knowledge_management_service.system_sync()


@app.post("/api/workspace/unified-execute", response_model=UnifiedWorkspaceResponse)
def unified_workspace_execute(payload: UnifiedWorkspaceRequest) -> UnifiedWorkspaceResponse:
    return unified_request_pipeline.run(payload)


@app.post("/api/core-intelligence/query", response_model=IntelligenceResponse)
def query_core_intelligence(payload: IntelligenceRequest) -> IntelligenceResponse:
    return engine.handle(payload)


@app.post("/api/customer/analyze", response_model=CustomerAnalyzeResponse)
def analyze_customer(payload: CustomerAnalyzeRequest) -> CustomerAnalyzeResponse:
    return customer_acquisition_workflow.run(payload)


@app.post("/api/market/analyze", response_model=MarketAnalysisResponse)
def analyze_market(payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
    return market_analysis_workflow.run(payload)


@app.post("/api/market/opportunities", response_model=MarketAnalysisResponse)
def analyze_market_opportunities(payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
    return market_opportunities_workflow.run(payload)


@app.post("/api/market/competitors", response_model=MarketAnalysisResponse)
def analyze_market_competitors(payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
    return market_competitors_workflow.run(payload)


@app.post("/api/market/seasonality", response_model=MarketAnalysisResponse)
def analyze_market_seasonality(payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
    return market_seasonality_workflow.run(payload)


@app.post("/api/market/pricing", response_model=MarketAnalysisResponse)
def analyze_market_pricing(payload: MarketAnalyzeRequest) -> MarketAnalysisResponse:
    return market_pricing_workflow.run(payload)


@app.post("/api/recommendations/generate", response_model=RecommendationResponse)
def generate_recommendations(payload: RecommendationRequest) -> RecommendationResponse:
    return recommendation_generate_workflow.run(payload)


@app.post("/api/recommendations/services", response_model=RecommendationResponse)
def recommend_services(payload: RecommendationRequest) -> RecommendationResponse:
    return recommendation_services_workflow.run(payload)


@app.post("/api/recommendations/campaign", response_model=RecommendationResponse)
def recommend_campaign(payload: RecommendationRequest) -> RecommendationResponse:
    return recommendation_campaign_workflow.run(payload)


@app.post("/api/recommendations/pricing", response_model=RecommendationResponse)
def recommend_pricing(payload: RecommendationRequest) -> RecommendationResponse:
    return recommendation_pricing_workflow.run(payload)


@app.post("/api/recommendations/next-actions", response_model=RecommendationResponse)
def recommend_next_actions(payload: RecommendationRequest) -> RecommendationResponse:
    return recommendation_next_actions_workflow.run(payload)


@app.post("/api/sales/analyze", response_model=SalesIntelligenceResponse)
def analyze_sales(payload: GrowthRequest) -> SalesIntelligenceResponse:
    orchestrated = marketing_orchestrator.execute(api_path="/api/sales/analyze", operation="sales.analyze", payload=payload.model_dump())
    return SalesIntelligenceResponse(**orchestrated.get("primary_result", {}))


@app.post("/api/campaign/analyze", response_model=CampaignIntelligenceResponse)
def analyze_campaign(payload: GrowthRequest) -> CampaignIntelligenceResponse:
    orchestrated = marketing_orchestrator.execute(api_path="/api/campaign/analyze", operation="campaign.analyze", payload=payload.model_dump())
    return CampaignIntelligenceResponse(**orchestrated.get("primary_result", {}))


@app.post("/api/content/analyze", response_model=ContentIntelligenceResponse)
def analyze_content(payload: GrowthRequest) -> ContentIntelligenceResponse:
    orchestrated = marketing_orchestrator.execute(api_path="/api/content/analyze", operation="content.analyze", payload=payload.model_dump())
    return ContentIntelligenceResponse(**orchestrated.get("primary_result", {}))


@app.post("/api/growth/execute", response_model=GrowthExecuteResponse)
def execute_growth(payload: GrowthRequest) -> GrowthExecuteResponse:
    return growth_workflow.run(payload)


@app.get("/api/ai/providers", response_model=list[ProviderRecord], response_model_exclude={"api_key"})
def list_ai_providers() -> list[ProviderRecord]:
    return provider_manager.list_providers()


@app.post("/api/ai/providers", response_model=ProviderRecord, response_model_exclude={"api_key"})
def add_ai_provider(payload: ProviderUpsertRequest) -> ProviderRecord:
    try:
        return provider_manager.add_provider(payload)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.put("/api/ai/providers/{provider_id}", response_model=ProviderRecord, response_model_exclude={"api_key"})
def update_ai_provider(provider_id: str, payload: ProviderUpsertRequest) -> ProviderRecord:
    try:
        return provider_manager.update_provider(provider_id, payload)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.delete("/api/ai/providers/{provider_id}")
def delete_ai_provider(provider_id: str) -> dict:
    try:
        provider_manager.delete_provider(provider_id)
        return {"deleted": True, "provider_id": provider_id}
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/enable", response_model=ProviderRecord, response_model_exclude={"api_key"})
def enable_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.enable_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/disable", response_model=ProviderRecord, response_model_exclude={"api_key"})
def disable_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.disable_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/priority", response_model=ProviderRecord, response_model_exclude={"api_key"})
def change_ai_provider_priority(provider_id: str, payload: ProviderPriorityUpdateRequest) -> ProviderRecord:
    try:
        return provider_manager.change_priority(provider_id, payload.priority)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/{provider_id}/default", response_model=ProviderRecord, response_model_exclude={"api_key"})
def set_default_ai_provider(provider_id: str) -> ProviderRecord:
    try:
        return provider_manager.set_default_provider(provider_id)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.post("/api/ai/providers/validate", response_model=ProviderValidationResult)
def validate_ai_provider(payload: ProviderUpsertRequest) -> ProviderValidationResult:
    result = provider_manager.validate_provider(payload)
    return ProviderValidationResult(**result)


@app.post("/api/ai/providers/test-connection", response_model=ProviderConnectionTestResult)
def test_ai_provider_connection(payload: ProviderConnectionTestRequest) -> ProviderConnectionTestResult:
    try:
        result = provider_manager.test_connection(
            provider_id=payload.provider_id,
            capability=payload.capability,
            operation_name=payload.operation_name,
        )
        return ProviderConnectionTestResult(**result)
    except ValueError as error:
        raise _provider_http_exception(error) from error


@app.get("/api/ai/providers/select/{capability}", response_model=ProviderSelectionResult)
def select_ai_provider(capability: AICapability, preferred_provider_id: str | None = None) -> ProviderSelectionResult:
    return provider_manager.select_provider(capability=capability, preferred_provider_id=preferred_provider_id)


@app.get("/api/ai/providers/routing-plan/{capability}")
def ai_provider_routing_plan(capability: AICapability, preferred_provider_id: str | None = None) -> dict:
    return ai_gateway.build_routing_plan(
        AIRequest(
            capability=capability,
            operation_name="provider_routing_plan",
            preferred_provider=preferred_provider_id,
        )
    )


# ─── AI Runtime endpoints (Marketing OS · production layer) ─────────────────
# These endpoints expose the new AI Runtime WITHOUT changing any V1 route.

_ai_runtime = get_ai_runtime()


@app.get("/api/ai-runtime/config")
def ai_runtime_config() -> dict:
    """Return the live runtime settings + configured providers."""
    return _ai_runtime.diagnostics().get("settings", {}) | {
        "configured_providers": _ai_runtime.router.configured_providers(),
        "total_providers": list(_ai_runtime.providers.keys()),
    }


@app.get("/api/ai-runtime/models")
def ai_runtime_models(provider: str | None = None) -> dict:
    specs = ai_runtime_list_models(provider)
    return {
        "count": len(specs),
        "provider_filter": provider,
        "models": [
            {
                "provider": spec.provider,
                "model": spec.model,
                "context_window": spec.context_window,
                "max_output": spec.max_output,
                "price_input_per_1m": spec.price_input_per_1m,
                "price_output_per_1m": spec.price_output_per_1m,
                "supports_tools": spec.supports_tools,
                "supports_vision": spec.supports_vision,
                "supports_json_mode": spec.supports_json_mode,
                "supports_streaming": spec.supports_streaming,
                "tier": spec.tier,
            }
            for spec in specs
        ],
    }


@app.get("/api/ai-runtime/health")
def ai_runtime_health() -> dict:
    snapshots = _ai_runtime.provider_snapshots()
    healthy = [s for s in snapshots if s.status == "healthy"]
    configured = [s for s in snapshots if s.configured]
    return {
        "status": "healthy" if healthy else ("degraded" if configured else "offline"),
        "providers": [s.model_dump(mode="json") for s in snapshots],
        "healthy_count": len(healthy),
        "configured_count": len(configured),
    }


@app.get("/api/ai-runtime/usage")
def ai_runtime_usage() -> dict:
    return {
        "tokens": _ai_runtime.tokens.snapshot(),
        "latency": _ai_runtime.monitor.per_provider(),
        "cache": _ai_runtime.cache.stats(),
    }


@app.get("/api/ai-runtime/logs")
def ai_runtime_logs(limit: int = 100, provider: str | None = None, status: str | None = None) -> dict:
    entries = _ai_runtime.logs.tail(limit=limit, provider=provider, status=status)
    return {"count": len(entries), "entries": entries}


@app.get("/api/ai-runtime/diagnostics")
def ai_runtime_diagnostics() -> dict:
    return _ai_runtime.diagnostics()


@app.get("/api/ai-runtime/prompts")
def ai_runtime_prompts(tag: str | None = None) -> dict:
    templates = _ai_runtime.prompt_registry.list_all(tag=tag)
    return {
        "count": len(templates),
        "tag_filter": tag,
        "templates": [
            {
                "name": tpl.name,
                "description": tpl.description,
                "variables": tpl.declared_variables(),
                "output_format": tpl.output_format,
                "tags": tpl.tags,
            }
            for tpl in templates
        ],
    }


@app.post("/api/ai-runtime/chat", response_model=AIRuntimeChatResponse)
def ai_runtime_chat(request: AIRuntimeChatRequest) -> AIRuntimeChatResponse:
    return _ai_runtime.chat(request)


@app.post("/api/ai-runtime/complete")
def ai_runtime_complete(request: AIRuntimeChatRequest) -> dict:
    """Convenience: single-shot completion, returns only content + usage."""
    response = _ai_runtime.chat(request)
    return {
        "content": response.content,
        "provider": response.provider,
        "model": response.model,
        "usage": response.usage.model_dump(),
        "cost_usd": response.cost_usd,
        "cached": response.cached,
        "parsed_json": response.parsed_json,
        "error": response.error,
    }


@app.post("/api/ai-runtime/cache/clear")
def ai_runtime_cache_clear() -> dict:
    _ai_runtime.cache.clear()
    return {"cleared": True, "stats": _ai_runtime.cache.stats()}



# ─── Executive Intelligence endpoints ──────────────────────────────────────
# The Executive is the top-level orchestrator: it understands the request,
# analyses it, plans, executes, evaluates, retries if needed, and approves
# before returning to the caller. All endpoints below are additive; NO
# existing route is modified.

_executive_engine = get_executive_engine()


@app.post("/api/executive/execute", response_model=ExecutiveResult)
def executive_execute(request: ExecutiveRequest) -> ExecutiveResult:
    """Full executive lifecycle: analyze → plan → execute → evaluate → approve."""
    return _executive_engine.execute(request)


@app.post("/api/executive/plan", response_model=ExecutiveResult)
def executive_plan(request: ExecutiveRequest) -> ExecutiveResult:
    """Plan-only (dry run): produces the ExecutionPlan without invoking brains."""
    return _executive_engine.plan_only(request)


@app.get("/api/executive/runs/{run_id}")
def executive_get_run(run_id: str) -> dict:
    result = _executive_engine.get_run(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail={"error": "run not found", "run_id": run_id})
    return result.model_dump(mode="json")


@app.get("/api/executive/runs")
def executive_recent_runs(limit: int = 20) -> dict:
    runs = _executive_engine.recent_runs(limit=limit)
    return {"count": len(runs), "runs": [r.model_dump(mode="json") for r in runs]}


@app.get("/api/executive/brains")
def executive_brains() -> dict:
    metadata = [meta.model_dump() for meta in _executive_engine.brains.list_metadata()]
    return {"count": len(metadata), "brains": metadata}


@app.get("/api/executive/diagnostics")
def executive_diagnostics() -> dict:
    return _executive_engine.diagnostics()


@app.get("/api/executive/logs")
def executive_logs(limit: int = 100, request_id: str | None = None, level: str | None = None) -> dict:
    entries = _executive_engine.logger.tail(limit=limit, request_id=request_id, level=level)
    return {"count": len(entries), "entries": entries}


@app.get("/api/executive/events")
def executive_events(limit: int = 100, kind: str | None = None) -> dict:
    events = _executive_engine.events.tail(limit=limit, kind=kind)
    return {"count": len(events), "events": [e.model_dump(mode="json") for e in events]}


@app.get("/api/executive/sessions")
def executive_sessions() -> dict:
    ids = _executive_engine.sessions.list_ids()
    return {
        "count": len(ids),
        "sessions": [
            _executive_engine.sessions.get_or_create(sid).snapshot() for sid in ids
        ],
    }


@app.get("/api/executive/sessions/{session_id}/runs")
def executive_session_runs(session_id: str, limit: int = 20) -> dict:
    session = _executive_engine.sessions.get_or_create(session_id)
    runs = session.recent(limit=limit)
    return {"session_id": session_id, "count": len(runs), "runs": [r.model_dump(mode="json") for r in runs]}


@app.post("/api/executive/runs/{run_id}/approve")
def executive_approve_run(run_id: str, decision: dict) -> dict:
    """Human override for a NEEDS_REVIEW run.
    Body: { "status": "approved" | "rejected", "reason": "..." }"""
    result = _executive_engine.get_run(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail={"error": "run not found", "run_id": run_id})
    status_raw = str(decision.get("status", "")).lower()
    reason = str(decision.get("reason", "human override"))
    try:
        target_status = ExecutiveApprovalStatus(status_raw)
    except ValueError:
        raise HTTPException(status_code=400, detail={"error": "invalid status", "value": status_raw})
    previous = result.approval
    from executive import ApprovalDecision as _ApprovalDecision
    result.approval = _ApprovalDecision(
        status=target_status, approver="human",
        reasons=list((previous.reasons if previous else [])) + [f"human override: {reason}"],
    )
    # Re-derive terminal status and message using the decision engine.
    from executive.decision import DecisionEngine
    engine = DecisionEngine()
    quality = result.quality
    if quality is not None:
        result.status = engine.terminal_status(result.approval, quality, result.steps, result.errors)
        result.final_message = engine.final_message(result.status, result.approval, quality)
    return result.model_dump(mode="json")



# ─── Brain Framework endpoints ─────────────────────────────────────────────
# The Brain Framework hosts every future brain. All endpoints are additive.

_brain_manager = get_brain_manager()

# Install the CompanyBrain into the framework (mirrors into Executive).
try:
    register_company_brain(_brain_manager)
except Exception as _company_brain_error:  # noqa: BLE001
    _logger.warning("company_brain registration failed: %s", _company_brain_error)

# Bulk-register every markdown-driven brain that ships in knowledge/brains/*.md.
# CompanyBrain is deliberately skipped here — it remains registered by its
# own package to preserve backwards-compatible metadata.
try:
    _md_brains = register_all_markdown_brains(
        manager=_brain_manager, skip={"company-brain.md", COMPANY_BRAIN_ID},
    )
    if _md_brains:
        _logger.info("markdown-driven brains registered: %s",
                     [b.id for b in _md_brains])
except Exception as _md_brain_error:  # noqa: BLE001
    _logger.warning("markdown_brain bulk registration failed: %s", _md_brain_error)


@app.get("/api/brains")
def brains_list() -> dict:
    statuses = _brain_manager.list_status()
    return {"count": len(statuses), "brains": [s.model_dump(mode="json") for s in statuses]}


@app.post("/api/brains/discover")
def brains_discover_and_load() -> dict:
    loaded = _brain_manager.discover_and_load()
    return {"count": len(loaded), "loaded": [b.id for b in loaded]}


@app.get("/api/brains/queue")
def brains_queue_snapshot(limit: int = 50) -> dict:
    tasks = _brain_manager.queue.snapshot(limit=limit)
    return {"pending": _brain_manager.queue.size(),
            "tasks": [t.model_dump(mode="json") for t in tasks]}


@app.post("/api/brains/queue/drain")
def brains_queue_drain(max_tasks: int = 50) -> dict:
    drained = _brain_manager.scheduler.drain(max_tasks=max_tasks)
    return {"count": len(drained), "tasks": [t.model_dump(mode="json") for t in drained]}


@app.post("/api/brains/collaborate")
def brains_collaborate(request: BrainCollaborationRequest) -> dict:
    result = _brain_manager.collaborate(request)
    return result.model_dump(mode="json")


@app.get("/api/brains/logs/tail")
def brains_logs_tail(limit: int = 100, brain_id: str | None = None, level: str | None = None) -> dict:
    entries = _brain_manager.logger.tail(limit=limit, brain_id=brain_id, level=level)
    return {"count": len(entries), "entries": entries}


@app.get("/api/brains/bus/tail")
def brains_bus_tail(limit: int = 100, topic: str | None = None) -> dict:
    messages = _brain_manager.bus.tail(limit=limit, topic=topic)
    return {"count": len(messages), "messages": [m.model_dump(mode="json") for m in messages]}


@app.get("/api/brains/diagnostics")
def brains_diagnostics() -> dict:
    return _brain_manager.diagnostics()


@app.get("/api/brains/monitoring")
def brains_monitoring() -> dict:
    return _brain_manager.diagnostics().get("monitoring", {})


@app.get("/api/brains/metrics/{brain_id}")
def brains_metrics(brain_id: str) -> dict:
    stats = _brain_manager.metrics.stats_of(brain_id)
    if stats is None:
        raise HTTPException(status_code=404, detail={"error": "no metrics for brain", "brain_id": brain_id})
    return stats.model_dump(mode="json")


@app.get("/api/brains/{brain_id}")
def brains_get(brain_id: str) -> dict:
    status = _brain_manager.get_status(brain_id)
    if status is None:
        raise HTTPException(status_code=404, detail={"error": "brain not found", "brain_id": brain_id})
    return status.model_dump(mode="json")


@app.post("/api/brains/{brain_id}/pause")
def brains_pause(brain_id: str) -> dict:
    if not _brain_manager.registry.has(brain_id):
        raise HTTPException(status_code=404, detail={"error": "brain not found"})
    state = _brain_manager.pause(brain_id)
    return {"brain_id": brain_id, "state": state.value}


@app.post("/api/brains/{brain_id}/resume")
def brains_resume(brain_id: str) -> dict:
    if not _brain_manager.registry.has(brain_id):
        raise HTTPException(status_code=404, detail={"error": "brain not found"})
    state = _brain_manager.resume(brain_id)
    return {"brain_id": brain_id, "state": state.value}


@app.post("/api/brains/{brain_id}/execute")
def brains_execute(brain_id: str, payload: dict) -> dict:
    action = str(payload.get("action") or "analyze")
    inputs = payload.get("inputs") or {}
    context = payload.get("context") or {}
    response = _brain_manager.execute(
        brain_id, action=action, inputs=inputs, context=context,
    )
    return response.model_dump(mode="json")


@app.post("/api/brains/{brain_id}/submit")
def brains_submit(brain_id: str, payload: dict) -> dict:
    if not _brain_manager.registry.has(brain_id):
        raise HTTPException(status_code=404, detail={"error": "brain not found"})
    task = _brain_manager.submit(
        brain_id,
        action=str(payload.get("action") or "analyze"),
        inputs=payload.get("inputs") or {},
        context=payload.get("context") or {},
    )
    return task.model_dump(mode="json")



# ─── Company Brain endpoints ───────────────────────────────────────────────
# Turns knowledge/brains/company-brain.md + knowledge/company/* into a
# queryable, LLM-answering brain. Read-only: never rewrites knowledge.

@app.get("/api/company_brain/status")
def company_brain_status() -> dict:
    status = _brain_manager.get_status(COMPANY_BRAIN_ID)
    if status is None:
        raise HTTPException(status_code=404, detail={"error": "company_brain not registered"})
    return status.model_dump(mode="json")


@app.get("/api/company_brain/knowledge")
def company_brain_knowledge() -> dict:
    brain = get_company_brain()
    return brain.knowledge_summary()


@app.get("/api/company_brain/knowledge/sources")
def company_brain_knowledge_sources() -> dict:
    brain = get_company_brain()
    bundle = brain.bundle
    return {
        "spec": {
            "key": bundle.spec.key,
            "filename": bundle.spec.filename,
            "path": bundle.spec.path,
            "size_bytes": bundle.spec.size_bytes,
            "role": bundle.spec.role,
        },
        "documents": [
            {
                "key": d.key,
                "filename": d.filename,
                "path": d.path,
                "size_bytes": d.size_bytes,
                "role": d.role,
            }
            for d in bundle.documents
        ],
        "missing": list(bundle.missing),
    }


@app.get("/api/company_brain/knowledge/sections")
def company_brain_knowledge_sections(document_key: str | None = None, limit: int = 200) -> dict:
    brain = get_company_brain()
    index = brain.index
    if document_key:
        sections = index.sections_of(document_key)
    else:
        sections = index.sections
    limit = max(1, min(int(limit or 200), 1000))
    payload = [s.to_dict() for s in sections[:limit]]
    return {"count": len(payload), "sections": payload,
            "documents": index.documents(), "total": len(sections)}


@app.get("/api/company_brain/search")
def company_brain_search(q: str, limit: int = 8, documents: str | None = None) -> dict:
    if not q or not q.strip():
        raise HTTPException(status_code=400, detail={"error": "query 'q' is required"})
    brain = get_company_brain()
    doc_keys = [d.strip() for d in documents.split(",") if d.strip()] if documents else None
    limit = max(1, min(int(limit or 8), 50))
    hits = brain.search(q, limit=limit, document_keys=doc_keys)
    return {"query": q, "count": len(hits), "matches": hits}


@app.post("/api/company_brain/ask")
def company_brain_ask(payload: dict) -> dict:
    action = str(payload.get("action") or "answer").strip().lower() or "answer"
    inputs = payload.get("inputs") or {}
    if "question" not in inputs and payload.get("question"):
        inputs["question"] = payload.get("question")
    if not isinstance(inputs, dict):
        raise HTTPException(status_code=400, detail={"error": "inputs must be an object"})
    context = payload.get("context") or {}
    response = _brain_manager.execute(
        COMPANY_BRAIN_ID, action=action, inputs=inputs, context=context,
    )
    return response.model_dump(mode="json")


@app.post("/api/company_brain/reload")
def company_brain_reload() -> dict:
    brain = get_company_brain()
    return brain.reload()

# ─── Markdown-Driven Brain endpoints (generic, one URL per brain) ─────────
# These endpoints work for every brain registered via
# `register_brain_from_markdown()` (customer_brain, market_brain, etc.).
# They live under `/api/markdown_brains/*` so they never collide with
# the framework-wide `/api/brains/*` endpoints or CompanyBrain's
# domain-specific `/api/company_brain/*` endpoints.

def _get_markdown_brain(brain_id: str) -> MarkdownDrivenBrain:
    brain = _brain_manager.registry.get(brain_id)
    if brain is None or not isinstance(brain, MarkdownDrivenBrain):
        raise HTTPException(
            status_code=404,
            detail={"error": "markdown brain not found", "brain_id": brain_id},
        )
    return brain


@app.get("/api/markdown_brains")
def markdown_brains_list() -> dict:
    brains = get_markdown_driven_brains()
    return {
        "count": len(brains),
        "catalog": [
            {"brain_id": e.brain_id, "spec_filename": e.spec_filename,
             "name": e.name, "priority": e.priority.value}
            for e in KNOWN_BRAINS
        ],
        "brains": [
            {"brain_id": b.id, "name": b.metadata.name,
             "priority": b.spec.priority.value,
             "sections_indexed": b.index.size(),
             "supporting_docs": [d.key for d in b.bundle.documents],
             "missing": list(b.bundle.missing)}
            for b in brains
        ],
    }


@app.get("/api/markdown_brains/{brain_id}/knowledge")
def markdown_brain_knowledge(brain_id: str) -> dict:
    return _get_markdown_brain(brain_id).knowledge_summary()


@app.get("/api/markdown_brains/{brain_id}/knowledge/sections")
def markdown_brain_sections(
    brain_id: str, document_key: str | None = None, limit: int = 200,
) -> dict:
    brain = _get_markdown_brain(brain_id)
    index = brain.index
    sections = index.sections_of(document_key) if document_key else index.sections
    limit = max(1, min(int(limit or 200), 1000))
    payload = [s.to_dict() for s in sections[:limit]]
    return {"count": len(payload), "sections": payload,
            "documents": index.documents(), "total": len(sections)}


@app.get("/api/markdown_brains/{brain_id}/search")
def markdown_brain_search(
    brain_id: str, q: str, limit: int = 8, documents: str | None = None,
) -> dict:
    if not q or not q.strip():
        raise HTTPException(status_code=400, detail={"error": "query 'q' is required"})
    brain = _get_markdown_brain(brain_id)
    doc_keys = [d.strip() for d in documents.split(",") if d.strip()] if documents else None
    limit = max(1, min(int(limit or 8), 50))
    hits = brain.search(q, limit=limit, document_keys=doc_keys)
    return {"brain_id": brain_id, "query": q, "count": len(hits), "matches": hits}


@app.post("/api/markdown_brains/{brain_id}/ask")
def markdown_brain_ask(brain_id: str, payload: dict) -> dict:
    _get_markdown_brain(brain_id)  # validate existence
    action = str(payload.get("action") or "answer").strip().lower() or "answer"
    inputs = payload.get("inputs") or {}
    if not isinstance(inputs, dict):
        raise HTTPException(status_code=400, detail={"error": "inputs must be an object"})
    if "question" not in inputs and payload.get("question"):
        inputs["question"] = payload.get("question")
    context = payload.get("context") or {}
    response = _brain_manager.execute(
        brain_id, action=action, inputs=inputs, context=context,
    )
    return response.model_dump(mode="json")


@app.post("/api/markdown_brains/{brain_id}/reload")
def markdown_brain_reload(brain_id: str) -> dict:
    return _get_markdown_brain(brain_id).reload()



# ─── Executive Orchestrator endpoint ──────────────────────────────────────
# Real multi-brain collaboration. Builds a shared orchestrator lazily so
# it always sees the up-to-date `_brain_manager`. Additive route — no
# existing endpoint is affected.

_orchestrator_singleton: ExecutiveOrchestrator | None = None


def _get_orchestrator() -> ExecutiveOrchestrator:
    global _orchestrator_singleton
    if _orchestrator_singleton is None:
        _orchestrator_singleton = ExecutiveOrchestrator(manager=_brain_manager)
    return _orchestrator_singleton


@app.post("/api/executive/orchestrate")
def executive_orchestrate(payload: dict) -> dict:
    try:
        request = OrchestrationRequest(**payload)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail={"error": str(exc)}) from exc
    if not request.objective or not request.objective.strip():
        raise HTTPException(status_code=400,
                            detail={"error": "objective is required"})
    report = _get_orchestrator().orchestrate(request)
    return report.model_dump(mode="json")


@app.get("/api/executive/orchestrate/dependencies")
def executive_orchestrate_dependencies() -> dict:
    from executive_orchestrator import DEFAULT_DEPENDENCIES
    return {"dependencies": DEFAULT_DEPENDENCIES}
