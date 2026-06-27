import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Tuple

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
