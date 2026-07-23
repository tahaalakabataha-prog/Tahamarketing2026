"""
Markdown-Driven Brain — main brain class.

The single generic `BaseBrain` subclass that every markdown-driven
brain uses. Instantiated with a `BrainConfig`; the runtime never
inherits its behaviour — different brains just carry different configs.
"""
from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from executive import BrainMetadata, BrainRequest, BrainResponse

from ai_runtime import AIRuntime, ChatRequest, ChatResponse, get_runtime
from brain_framework.base import BaseBrain
from brain_framework.contracts import BrainSpec

from .config import BrainConfig
from .context import MarkdownContextBuilder, RequestContext
from .index import KnowledgeSection, MarkdownKnowledgeIndex
from .loader import KnowledgeBundle, MarkdownKnowledgeLoader
from .prompts import BuiltPrompt, MarkdownPromptBuilder


# Actions the framework understands. Any other action is downgraded
# to `answer` before execution so the brain remains forward-compatible.
DEFAULT_ACTIONS: List[str] = [
    "answer", "describe", "identity", "verify_alignment",
    "provide_context", "search", "analyze", "generate", "review",
    "plan", "any",
]


def _build_metadata(config: BrainConfig) -> BrainMetadata:
    return BrainMetadata(
        id=config.brain_id,
        name=config.name,
        specialty=config.specialty,
        description=config.description or config.specialty,
        capabilities=list(config.capabilities),
        supported_actions=list(config.supported_actions) or list(DEFAULT_ACTIONS),
        keywords=list(config.keywords),
        confidence_baseline=config.confidence_baseline,
        version=config.version,
        tags=list(config.tags),
    )


class MarkdownDrivenBrain(BaseBrain):
    """
    Generic brain wired to a markdown spec file plus any supporting docs.

    Everything a domain brain needs (loading, indexing, context, prompt,
    AI Runtime call, sources, error handling) is inherited — subclasses
    only need to pass a different `BrainConfig` at construction time.
    """

    def __init__(
        self,
        config: BrainConfig,
        *,
        loader: Optional[MarkdownKnowledgeLoader] = None,
        runtime: Optional[AIRuntime] = None,
        prompt_builder: Optional[MarkdownPromptBuilder] = None,
    ) -> None:
        self._config = config
        metadata = _build_metadata(config)
        spec = BrainSpec(
            id=metadata.id,
            metadata=metadata,
            version=metadata.version,
            priority=config.priority,
            tags=list(config.tags),
            autoload=True,
            max_concurrency=config.max_concurrency,
        )
        super().__init__(metadata, spec=spec)
        self._loader = loader or MarkdownKnowledgeLoader(
            spec_filename=config.spec_filename,
            project_root=config.project_root,
            spec_dir=config.spec_dir,
            default_supporting_paths=list(config.default_supporting_paths),
        )
        self._runtime_override = runtime
        self._prompt_builder = prompt_builder or MarkdownPromptBuilder(config)
        self._bundle: Optional[KnowledgeBundle] = None
        self._index: Optional[MarkdownKnowledgeIndex] = None
        self._context_builder: Optional[MarkdownContextBuilder] = None
        self._lock = threading.Lock()

    # ── introspection ──
    @property
    def config(self) -> BrainConfig:
        return self._config

    @property
    def index(self) -> MarkdownKnowledgeIndex:
        if self._index is None:
            self._load()
        assert self._index is not None
        return self._index

    @property
    def bundle(self) -> KnowledgeBundle:
        if self._bundle is None:
            self._load()
        assert self._bundle is not None
        return self._bundle

    @property
    def context_builder(self) -> MarkdownContextBuilder:
        if self._context_builder is None:
            self._load()
        assert self._context_builder is not None
        return self._context_builder

    @property
    def prompt_builder(self) -> MarkdownPromptBuilder:
        return self._prompt_builder

    # ── lifecycle ──
    def on_load(self) -> None:
        self._load()

    def reload(self) -> Dict[str, Any]:
        with self._lock:
            self._bundle = None
            self._index = None
            self._context_builder = None
        self._load()
        return self.knowledge_summary()

    def _load(self) -> None:
        with self._lock:
            if self._bundle is not None and self._index is not None:
                return
            bundle = self._loader.load()
            # The spec doc gets a small priority boost so its wording
            # dominates when it happens to match the query.
            priority = {bundle.spec.key: 0.15}
            index = MarkdownKnowledgeIndex(bundle, priority_boost=priority)
            self._bundle = bundle
            self._index = index
            self._context_builder = MarkdownContextBuilder(self._config, index)

    # ── public knowledge surface ──
    def knowledge_summary(self) -> Dict[str, Any]:
        bundle = self.bundle
        return {
            "brain_id": self.id,
            "spec": {"key": bundle.spec.key, "filename": bundle.spec.filename,
                     "path": bundle.spec.path, "size_bytes": bundle.spec.size_bytes,
                     "role": bundle.spec.role},
            "documents": [
                {"key": d.key, "filename": d.filename, "path": d.path,
                 "size_bytes": d.size_bytes, "role": d.role}
                for d in bundle.documents
            ],
            "missing": list(bundle.missing),
            "sections_indexed": self.index.size(),
            "loaded_at": bundle.loaded_at.isoformat(),
        }

    def search(
        self,
        query: str,
        *,
        limit: int = 8,
        document_keys: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        hits = self.index.search(query, limit=limit, document_keys=document_keys)
        return [{**s.to_dict(), "score": score} for s, score in hits]

    # ── main entrypoint ──
    def run(self, request: BrainRequest) -> BrainResponse:
        supported = set(self.metadata.supported_actions)
        action = (request.action or "answer").strip().lower()
        if action == "any":
            action = "answer"
        if action not in supported:
            action = "answer"

        context = self.context_builder.build(
            request_id=request.request_id,
            action=action,
            inputs=dict(request.inputs or {}),
        )
        if action == "search":
            return _build_search_response(self.id, request, context)
        prompt = self._prompt_builder.build(context)
        chat_response = self._invoke_runtime(prompt, request)
        return _build_ai_response(
            self.id, request, action=action,
            context=context, chat=chat_response,
            baseline_confidence=self.metadata.confidence_baseline,
        )

    # ── ai runtime wiring ──
    def _invoke_runtime(self, prompt: BuiltPrompt, request: BrainRequest) -> ChatResponse:
        runtime = self._runtime_override or get_runtime()
        temperature = _coerce_float(
            request.inputs.get("temperature"), self._config.default_temperature,
        )
        max_tokens = _coerce_int(
            request.inputs.get("max_tokens"), self._config.default_max_tokens,
        )
        chat_request = ChatRequest(
            messages=prompt.messages,
            temperature=temperature,
            max_tokens=max_tokens,
            correlation_id=request.correlation_id,
            conversation_id=request.inputs.get("conversation_id"),
            metadata={"brain_id": self.id, "action": request.action},
        )
        return runtime.chat(chat_request)


# ── helpers ────────────────────────────────────────────────────────────────
def _coerce_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _sources_from_sections(sections: List[KnowledgeSection]) -> List[Dict[str, Any]]:
    seen: set[str] = set()
    sources: List[Dict[str, Any]] = []
    for section in sections:
        if section.document_key in seen:
            continue
        seen.add(section.document_key)
        sources.append({
            "document_key": section.document_key,
            "document_filename": section.document_filename,
        })
    return sources


def _build_search_response(
    brain_id: str, request: BrainRequest, context: RequestContext,
) -> BrainResponse:
    matches = [s.to_dict() for s in context.sections]
    return BrainResponse(
        brain_id=brain_id,
        step_id=request.step_id,
        status="completed",
        output={
            "action": "search",
            "question": context.question,
            "matches": matches,
            "documents_indexed": context.supplementary.get("documents_indexed", []),
            "sections_indexed": context.supplementary.get("sections_indexed", 0),
        },
        confidence=0.85 if matches else 0.3,
        reasoning=[
            f"{brain_id} search returned {len(matches)} section(s) "
            f"for query='{context.question or '(none)'}'"
        ],
        metadata={"sources": _sources_from_sections(context.sections)},
    )


def _build_ai_response(
    brain_id: str, request: BrainRequest, *,
    action: str, context: RequestContext,
    chat: ChatResponse, baseline_confidence: float,
) -> BrainResponse:
    sources = _sources_from_sections(context.sections)
    if chat.error:
        return BrainResponse(
            brain_id=brain_id,
            step_id=request.step_id,
            status="failed",
            output={
                "action": action,
                "question": context.question,
                "answer": "",
                "sources": sources,
                "used_sections": [s.id for s in context.sections],
            },
            confidence=0.0,
            errors=[chat.error],
            reasoning=[
                f"{brain_id} failed to reach provider={chat.provider} "
                f"model={chat.model}: {chat.error}"
            ],
            metadata={
                "provider": chat.provider, "model": chat.model,
                "latency_ms": chat.latency_ms, "sources": sources,
            },
        )
    confidence = min(1.0, baseline_confidence + 0.05 * min(len(context.sections), 4))
    return BrainResponse(
        brain_id=brain_id,
        step_id=request.step_id,
        status="completed",
        output={
            "action": action,
            "question": context.question,
            "answer": chat.content,
            "sources": sources,
            "used_sections": [s.id for s in context.sections],
        },
        confidence=confidence,
        reasoning=[
            f"{brain_id} answered action='{action}' with "
            f"{len(context.sections)} grounded section(s) via "
            f"{chat.provider}/{chat.model}"
        ],
        metadata={
            "provider": chat.provider, "model": chat.model,
            "latency_ms": chat.latency_ms,
            "input_tokens": chat.usage.input_tokens,
            "output_tokens": chat.usage.output_tokens,
            "cost_usd": chat.cost_usd, "cached": chat.cached,
            "sources": sources,
        },
    )
