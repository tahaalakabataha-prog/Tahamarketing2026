from typing import Any, Dict, List

from orchestrator.orchestrator import MarketingOrchestrator
from task_engine import TaskEngine, default_task_registry
from task_engine.planner import TaskPlanner
from unified_workspace.marketing_draft import build_marketing_draft
from unified_workspace.shop_knowledge import SHOP, classify_product
from unified_workspace.models import UnifiedWorkspaceRequest, UnifiedWorkspaceResponse


class UnifiedRequestPipeline:
    def __init__(self, orchestrator: MarketingOrchestrator, task_engine: TaskEngine | None = None, knowledge_service=None):
        self.orchestrator = orchestrator
        self.knowledge_service = knowledge_service
        # Optional Task Engine observer. Fully internal: it never touches the
        # returned response — only records a Task ledger entry per run so the
        # future AI Runtime can consume V1 executions as Tasks. Default to a
        # dedicated instance so tests can inspect the ledger without touching
        # a shared singleton.
        self.task_engine = task_engine or TaskEngine(
            registry=default_task_registry,
            planner=TaskPlanner(default_task_registry),
        )

    def run(self, payload: UnifiedWorkspaceRequest) -> UnifiedWorkspaceResponse:
        if not payload.request_text.strip():
            raise ValueError("Product is required")
        normalized_payload = self._normalize_payload(payload)
        orchestrated = self.orchestrator.execute(
            api_path="/api/workspace/unified-execute",
            operation="growth.execute",
            payload=normalized_payload,
        )
        service_results = orchestrated.get("services", {})
        executed_processes = self._build_executed_processes(orchestrated)
        analysis = self._build_analysis(service_results)
        recommendations = self._build_recommendations(service_results)
        growth_plan = self._build_growth_plan(service_results)
        next_steps = self._build_next_steps(service_results)
        response = UnifiedWorkspaceResponse(
            marketing_draft=build_marketing_draft(payload.request_text, payload.customer_description, self._marketing_profile(payload.request_text)),
            request_text=payload.request_text,
            normalized_request=normalized_payload,
            pipeline={
                "stages": [
                    "receive_request",
                    "analyze_request",
                    "task_intelligence",
                    "process_or_workflow_selection",
                    "capability_execution",
                    "result_aggregation",
                    "workspace_rendering",
                ],
                "selected_services": orchestrated.get("selected_services", []),
                "executed_services": orchestrated.get("executed_services", []),
                "primary_intent": orchestrated.get("shared_context", {}).get("execution_plan", {}).get("primary_intent"),
                "task_type": orchestrated.get("shared_context", {}).get("execution_plan", {}).get("task_type"),
                "reasoning": orchestrated.get("shared_context", {}).get("execution_plan", {}).get("reasoning", []),
            },
            analysis=analysis,
            recommendations=recommendations,
            growth_plan=growth_plan,
            next_steps=next_steps,
            executed_processes=executed_processes,
            service_results=service_results,
            business_process=orchestrated.get("shared_context", {}).get("business_process"),
            errors=orchestrated.get("errors", []),
        )

        # Internal-only Task Engine observation. Fire-and-forget: any failure
        # here MUST NOT affect the response returned to the client.
        try:
            self.task_engine.observe(response, task_id="growth_strategy")
        except Exception:  # noqa: BLE001 — defensive by contract
            pass

        return response

    def _marketing_profile(self, product: str) -> dict | None:
        """Select the most specific active product profile; never match substrings."""
        import json
        import re
        import unicodedata

        if not self.knowledge_service:
            return None

        def normalize(value: str) -> str:
            value = unicodedata.normalize("NFKC", value).casefold()
            value = value.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه"}))
            return " ".join(re.findall(r"[^\W_]+", value, flags=re.UNICODE))

        normalized_product = normalize(product)
        matches = []
        for item in self.knowledge_service.list_items().items:
            if item.category != "marketing-product" or item.status != "active":
                continue
            try:
                data = json.loads(item.body)
            except (ValueError, TypeError):
                continue
            if not isinstance(data, dict):
                continue
            terms = data.get("terms", [])
            if not isinstance(terms, list):
                continue
            keys = ("category", "audience", "angle", "visual", "check")
            if not all(isinstance(data.get(k), str) and data[k].strip() for k in keys):
                continue
            channels = data.get("channels", ["واتساب الأعمال", "فيسبوك"])
            if not isinstance(channels, list) or not channels or not all(isinstance(c, str) and c.strip() for c in channels):
                continue
            for term in terms:
                if not isinstance(term, str):
                    continue
                normalized_term = normalize(term)
                if normalized_term and re.search(r"(?<!\w)" + re.escape(normalized_term) + r"(?!\w)", normalized_product):
                    matches.append((len(normalized_term), item.path if hasattr(item, "path") else "", {k: data[k] for k in (*keys, "channels")}))
        if not matches:
            return None
        matches.sort(key=lambda entry: (-entry[0], entry[1]))
        return matches[0][2]

    def _normalize_payload(self, payload: UnifiedWorkspaceRequest) -> Dict[str, Any]:
        request_text = payload.request_text.strip()
        return {
            "objective": request_text,
            "request_text": request_text,
            "customer_description": payload.customer_description or classify_product(request_text)["audience"],
            "sector": payload.sector or self._infer_sector(request_text),
            "business_size": payload.business_size or "متوسط",
            "needs": payload.needs or self._infer_needs(request_text),
            "business_context": payload.business_context or f'{SHOP["name"]}، {SHOP["location"]}؛ الخدمات: {"، ".join(SHOP["services"])}؛ الأولوية: {SHOP["priority"]}',
            "current_offer": payload.current_offer or "غير محدد",
            "constraints": payload.constraints,
            "focus_area": "generate",
        }

    def _infer_sector(self, request_text: str) -> str:
        text = request_text.lower()
        if any(token in text for token in ["قلم", "أقلام", "درع", "دروع", "طباعة", "ليزر", "هدية", "هدايا", "ميدالية", "كوب", "محفظة"]):
            return "الطباعة والهدايا الدعائية"
        if any(token in text for token in ["مطعم", "كافيه", "كوفي"]):
            return "المطاعم والكافيهات"
        if any(token in text for token in ["شرك", "مؤسس"]):
            return "الشركات"
        return "عام"

    def _infer_needs(self, request_text: str) -> List[str]:
        keywords = {
            "هوية": "هوية بصرية",
            "تغليف": "تغليف",
            "حملة": "حملة تسويقية",
            "محتوى": "محتوى",
            "مبيعات": "رفع المبيعات",
            "تسعير": "تسعير",
        }
        matched = [value for key, value in keywords.items() if key in request_text]
        return matched or ["تحليل موحد", "توصية تشغيلية"]

    def _build_analysis(self, service_results: Dict[str, Any]) -> Dict[str, Any]:
        customer = service_results.get("customer", {})
        market = service_results.get("market", {})
        return {
            "customer_summary": customer.get("customer_profile", {}).get("summary") or customer.get("customer_segment") or "لا يوجد تحليل عميل بعد",
            "market_summary": market.get("market_summary") or "لا يوجد تحليل سوق بعد",
            "confidence": max(customer.get("confidence_score", 0), market.get("confidence_score", 0)),
        }

    def _build_recommendations(self, service_results: Dict[str, Any]) -> Dict[str, Any]:
        recommendation = service_results.get("recommendation", {})
        return {
            "decision": recommendation.get("recommended_decision") or "لا توجد توصية موحدة بعد",
            "services": recommendation.get("recommended_services", []),
            "campaign": recommendation.get("recommended_campaign", []),
            "pricing": recommendation.get("recommended_pricing_strategy", []),
            "next_actions": recommendation.get("recommended_next_actions", []),
            "confidence": recommendation.get("confidence_score", 0),
        }

    def _build_growth_plan(self, service_results: Dict[str, Any]) -> Dict[str, Any]:
        growth = service_results.get("growth", {})
        return {
            "summary": growth.get("growth_summary") or "لا توجد خطة نمو بعد",
            "decision": growth.get("growth_decision") or "لا يوجد قرار نمو بعد",
            "sales": growth.get("sales", {}),
            "campaign": growth.get("campaign", {}),
            "content": growth.get("content", {}),
            "confidence": growth.get("confidence_score", 0),
        }

    def _build_next_steps(self, service_results: Dict[str, Any]) -> List[str]:
        growth_steps = service_results.get("growth", {}).get("unified_next_actions", [])
        recommendation_steps = service_results.get("recommendation", {}).get("recommended_next_actions", [])
        customer_steps = service_results.get("customer", {}).get("customer_action_plan", [])
        merged: List[str] = []
        for item in [*growth_steps, *recommendation_steps, *customer_steps]:
            if item and item not in merged:
                merged.append(item)
        return merged[:8]

    def _build_executed_processes(self, orchestrated: Dict[str, Any]) -> List[dict]:
        shared = orchestrated.get("shared_context", {})
        business_process = shared.get("business_process")
        if not business_process:
            return []
        return [
            {
                "process_id": business_process.get("process_id"),
                "name": business_process.get("name"),
                "state": business_process.get("state"),
                "completed_capabilities": business_process.get("completed_capabilities", []),
                "failed_capabilities": business_process.get("failed_capabilities", []),
                "execution_sequence": business_process.get("execution_sequence", []),
            }
        ]