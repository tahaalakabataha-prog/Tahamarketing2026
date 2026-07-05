import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar, Dict, List, Tuple

from core_intelligence.engine import CoreIntelligenceEngine
from core_intelligence.models import IntelligenceRequest, IntelligenceResponse


@dataclass(frozen=True)
class ServiceMetadata:
    service_name: str
    domain: str
    description: str
    version: str = "1.0"


@dataclass(frozen=True)
class ServiceConfiguration:
    requested_engines: List[str] = field(default_factory=list)
    max_sections: int = 12
    include_shared_knowledge: bool = True
    confidence_floor: float = 0.0
    confidence_ceiling: float = 100.0


class BaseIntelligenceService:
    plugin_key: ClassVar[str | None] = None
    supported_operations: ClassVar[Dict[str, str]] = {}
    api_paths: ClassVar[List[str]] = []
    routing_keywords: ClassVar[List[str]] = []
    request_model: ClassVar[Any] = None
    response_model: ClassVar[Any] = None
    execution_order: ClassVar[int] = 100
    _plugin_registry: ClassVar[Dict[str, type]] = {}

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        plugin_key = getattr(cls, "plugin_key", None)
        if plugin_key:
            BaseIntelligenceService._plugin_registry[plugin_key] = cls

    def __init__(
        self,
        core_engine: CoreIntelligenceEngine,
        metadata: ServiceMetadata,
        config: ServiceConfiguration,
    ):
        self.core_engine = core_engine
        self.knowledge_service = core_engine.knowledge_service
        self.metadata = metadata
        self.config = config
        self.logger = logging.getLogger(f"services.{metadata.service_name}")

    @classmethod
    def registered_plugins(cls) -> Dict[str, type]:
        return dict(cls._plugin_registry)

    @classmethod
    def plugin_definition(cls) -> Dict[str, Any]:
        return {
            "plugin_key": cls.plugin_key,
            "supported_operations": list(cls.supported_operations.keys()),
            "api_paths": list(cls.api_paths),
            "execution_order": cls.execution_order,
        }

    def execute_service_operation(self, operation_name: str, handler: Callable[[], Any]) -> Any:
        self.logger.info(
            "Starting service operation",
            extra={
                "service": self.metadata.service_name,
                "operation": operation_name,
                "domain": self.metadata.domain,
            },
        )
        try:
            result = handler()
            self.logger.info(
                "Completed service operation",
                extra={
                    "service": self.metadata.service_name,
                    "operation": operation_name,
                    "domain": self.metadata.domain,
                },
            )
            return result
        except Exception:
            self.logger.exception(
                "Service operation failed",
                extra={
                    "service": self.metadata.service_name,
                    "operation": operation_name,
                    "domain": self.metadata.domain,
                },
            )
            raise

    def can_handle(self, context: Any) -> bool:
        if context.operation in self.supported_operations:
            return True
        if context.api_path in self.api_paths:
            return True

        searchable_text = self.normalize_arabic(
            f"{context.operation} {context.api_path} {' '.join(str(value) for value in context.payload.values())}"
        )
        return any(self.normalize_arabic(keyword) in searchable_text for keyword in self.routing_keywords)

    def execute_from_context(self, context: Any) -> Dict[str, Any]:
        handler_name = self.supported_operations.get(context.operation)
        if not handler_name:
            raise ValueError(f"Unsupported operation '{context.operation}' for service '{self.metadata.service_name}'")

        handler = getattr(self, handler_name)
        payload = self._coerce_request_payload(context.payload)
        result = self.execute_service_operation(handler_name, lambda: handler(payload))
        normalized_result = self._coerce_result_payload(result)
        return {
            "service_key": self.plugin_key or self.metadata.service_name,
            "result": normalized_result,
            "shared_context": self.extract_shared_context(normalized_result),
            "service_metadata": {
                "service_name": self.metadata.service_name,
                "domain": self.metadata.domain,
                "description": self.metadata.description,
                "version": self.metadata.version,
                "execution_order": self.execution_order,
            },
        }

    def build_context(self, **kwargs: Any) -> Dict[str, Any]:
        context: Dict[str, Any] = {}
        for key, value in kwargs.items():
            if value is None:
                continue
            if isinstance(value, list):
                context[key] = ", ".join(str(item) for item in value if item is not None)
            else:
                context[key] = value
        return context

    def execute_query(
        self,
        objective: str,
        context: Dict[str, Any] | None = None,
        requested_engines: List[str] | None = None,
        max_sections: int | None = None,
    ) -> IntelligenceResponse:
        request = IntelligenceRequest(
            objective=objective,
            requested_engines=requested_engines or self.config.requested_engines,
            context=context or {},
            max_sections=max_sections or self.config.max_sections,
        )
        return self.core_engine.handle(request)

    def get_shared_knowledge(self, intelligence_response: IntelligenceResponse, limit: int | None = None) -> List[Dict[str, Any]]:
        matches = intelligence_response.shared_matches[:limit] if limit else intelligence_response.shared_matches
        return [
            {
                "title": match.title,
                "source_file": match.source_file,
                "score": match.score,
                "excerpt": match.excerpt,
            }
            for match in matches
        ]

    def calculate_confidence_score(self, base_score: float, signals: List[float]) -> float:
        score = base_score + sum(signals)
        bounded = max(self.config.confidence_floor, min(self.config.confidence_ceiling, score))
        return round(float(bounded), 2)

    def build_standard_result(self, intelligence_response: IntelligenceResponse, payload: Dict[str, Any]) -> Dict[str, Any]:
        result = {
            **payload,
            "core_intelligence_request_id": intelligence_response.request_id,
            "selected_engines": intelligence_response.routing.selected_engines,
            "selected_knowledge_files": intelligence_response.routing.selected_knowledge_files,
        }
        if self.config.include_shared_knowledge:
            result["_shared_knowledge"] = self.get_shared_knowledge(intelligence_response)
        return result

    def extract_shared_context(self, normalized_result: Dict[str, Any]) -> Dict[str, Any]:
        shared_context: Dict[str, Any] = {}
        if "_shared_knowledge" in normalized_result:
            shared_context["shared_knowledge"] = normalized_result["_shared_knowledge"]
        if "selected_engines" in normalized_result:
            shared_context["selected_engines"] = normalized_result["selected_engines"]
        if "selected_knowledge_files" in normalized_result:
            shared_context["selected_knowledge_files"] = normalized_result["selected_knowledge_files"]
        return shared_context

    def get_context_service_result(self, context: Any, service_key: str) -> Dict[str, Any] | None:
        service_results = context.shared_state.get("service_results", {}) if hasattr(context, "shared_state") else {}
        result = service_results.get(service_key)
        return result if isinstance(result, dict) else None

    def _coerce_request_payload(self, payload: Any) -> Any:
        if self.request_model is None or isinstance(payload, self.request_model):
            return payload
        if hasattr(self.request_model, "model_validate"):
            return self.request_model.model_validate(payload)
        return self.request_model(**payload)

    def _coerce_result_payload(self, result: Any) -> Dict[str, Any]:
        if hasattr(result, "model_dump"):
            return result.model_dump()
        if isinstance(result, dict):
            return result
        if hasattr(result, "dict"):
            return result.dict()
        raise TypeError(f"Unsupported result type for service '{self.metadata.service_name}'")

    def extract_numbered_sections(self, relative_path: str) -> List[Tuple[str, str]]:
        text = self.knowledge_service.read_text(relative_path)
        pattern = re.compile(r"^\s*(\d+\.\s+.+)$", re.MULTILINE)
        matches = list(pattern.finditer(text))
        sections: List[Tuple[str, str]] = []
        for index, match in enumerate(matches):
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            title = match.group(1).strip()
            body = text[start:end].strip()
            sections.append((title, body))
        return sections

    def extract_bullets_after_heading(self, text: str, heading: str) -> List[str]:
        pattern = re.compile(rf"{re.escape(heading)}\s*(.*?)(?:\n---\n|\Z)", re.DOTALL)
        match = pattern.search(text)
        if not match:
            return []
        block = match.group(1)
        bullets = []
        for line in block.splitlines():
            clean = line.strip()
            if clean.startswith("-"):
                bullets.append(clean.lstrip("- ").strip().rstrip("."))
        return bullets

    def extract_text_after_heading(self, text: str, heading: str) -> str:
        pattern = re.compile(rf"{re.escape(heading)}\s*(.*?)(?:\n---\n|\Z)", re.DOTALL)
        match = pattern.search(text)
        if not match:
            return ""
        lines = [line.strip() for line in match.group(1).splitlines() if line.strip() and line.strip() != "---"]
        return " ".join(lines)

    def clean_numbered_title(self, title: str) -> str:
        return re.sub(r"^\s*\d+\.\s*", "", title).strip()

    def normalize_arabic(self, text: str) -> str:
        normalized = text.lower().strip()
        normalized = normalized.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
        normalized = normalized.replace("ة", "ه").replace("ى", "ي")
        normalized = re.sub(r"[^\w\u0600-\u06FF\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized)
        return normalized.strip()

    def tokenize(self, text: str) -> List[str]:
        return list(dict.fromkeys(re.findall(r"[\w\u0600-\u06FF]{2,}", self.normalize_arabic(text))))
