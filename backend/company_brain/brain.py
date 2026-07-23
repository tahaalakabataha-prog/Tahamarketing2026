"""
Company Brain — Runnable brain class.

Subclass of `brain_framework.BaseBrain`. Wires the loader, index,
context-builder, prompt-builder and AI Runtime into a single
`run(BrainRequest) -> BrainResponse` pipeline. Zero mocks: the AI
Runtime is the real one; if no provider is configured its response
carries an `error` field which we surface transparently.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from executive import BrainCapability, BrainMetadata, BrainRequest, BrainResponse

from ai_runtime import AIRuntime, ChatRequest, ChatResponse, get_runtime
from brain_framework.base import BaseBrain
from brain_framework.contracts import BrainPriorityTier, BrainSpec

from .context import CompanyContext, CompanyContextBuilder, SUPPORTED_ACTIONS
from .index import CompanyKnowledgeIndex, KnowledgeSection
from .loader import CompanyKnowledgeLoader, KnowledgeBundle
from .prompts import BuiltPrompt, CompanyPromptBuilder


COMPANY_BRAIN_ID = "company_brain"


def _default_metadata() -> BrainMetadata:
    return BrainMetadata(
        id=COMPANY_BRAIN_ID,
        name="Company Brain",
        specialty="corporate identity, services, positioning, brand voice, pricing policy",
        description=(
            "Central authoritative source for everything the platform knows "
            "about Taha Marketing Brain’s organisation, identity, services, "
            "pricing policy, brand voice, and operational capabilities."
        ),
        capabilities=[
            BrainCapability(id="company_identity",
                            name="Company Identity",
                            description="Vision, mission, values, positioning."),
            BrainCapability(id="company_services",
                            name="Company Services",
                            description="Service catalog and offerings."),
            BrainCapability(id="brand_voice",
                            name="Brand Voice",
                            description="Tone of voice and messaging rules."),
            BrainCapability(id="pricing_policy",
                            name="Pricing Policy",
                            description="Pricing rules and discount policy."),
            BrainCapability(id="alignment_verification",
                            name="Alignment Verification",
                            description="Verify proposals against company values."),
            BrainCapability(id="company_context",
                            name="Company Context",
                            description="Provide company grounding to other brains."),
        ],
        supported_actions=list(SUPPORTED_ACTIONS),
        keywords=[
            "company", "identity", "brand", "voice", "pricing", "services",
            "شركة", "هوية", "خدمات", "تسعير", "برأند", "علامة",
        ],
        confidence_baseline=0.75,
        version="1.0.0",
        tags=["core", "company", "knowledge"],
    )


class CompanyBrain(BaseBrain):
    """
    Runnable Company Brain. Loads its knowledge on `on_load()`, indexes
    it, and uses the AI Runtime to answer requests grounded exclusively
    in that knowledge.
    """

    def __init__(
        self,
        *,
        project_root: Optional[Path] = None,
        loader: Optional[CompanyKnowledgeLoader] = None,
        runtime: Optional[AIRuntime] = None,
        prompt_builder: Optional[CompanyPromptBuilder] = None,
        metadata: Optional[BrainMetadata] = None,
        default_temperature: float = 0.2,
        default_max_tokens: int = 800,
        max_sections: int = 6,
    ) -> None:
        meta = metadata or _default_metadata()
        spec = BrainSpec(
            id=meta.id,
            metadata=meta,
            version=meta.version,
            priority=BrainPriorityTier.P0,
            tags=["core", "company"],
            autoload=True,
            max_concurrency=2,
        )
        super().__init__(meta, spec=spec)
        self._loader = loader or CompanyKnowledgeLoader(project_root=project_root)
        self._runtime_override = runtime
        self._prompt_builder = prompt_builder or CompanyPromptBuilder()
        self._default_temperature = default_temperature
        self._default_max_tokens = default_max_tokens
        self._max_sections = max_sections

        self._bundle: Optional[KnowledgeBundle] = None
        self._index: Optional[CompanyKnowledgeIndex] = None
        self._context_builder: Optional[CompanyContextBuilder] = None
        self._lock = threading.Lock()

    # ── introspection ──
    @property
    def index(self) -> CompanyKnowledgeIndex:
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
    def context_builder(self) -> CompanyContextBuilder:
        if self._context_builder is None:
            self._load()
        assert self._context_builder is not None
        return self._context_builder

    @property
    def prompt_builder(self) -> CompanyPromptBuilder:
        return self._prompt_builder

    # ── lifecycle ──
    def on_load(self) -> None:
        self._load()

    def reload(self) -> Dict[str, Any]:
        """Force-reload knowledge from disk (never rewrites files)."""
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
            index = CompanyKnowledgeIndex(bundle)
            self._bundle = bundle
            self._index = index
            self._context_builder = CompanyContextBuilder(index)

    # ── public knowledge surface ──
    def knowledge_summary(self) -> Dict[str, Any]:
        bundle = self.bundle
        return {
            "spec": {"key": bundle.spec.key, "path": bundle.spec.path,
                     "size_bytes": bundle.spec.size_bytes},
            "documents": [
                {"key": d.key, "path": d.path, "size_bytes": d.size_bytes}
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
        return [
            {**section.to_dict(), "score": score}
            for section, score in hits
        ]

    # ── main entrypoint ──
    def run(self, request: BrainRequest) -> BrainResponse:
        action = (request.action or "answer").strip().lower()
        if action == "any":
            action = "answer"
        if action not in SUPPORTED_ACTIONS:
            action = "answer"

        context = self.context_builder.build(
            request_id=request.request_id,
            action=action,
            inputs=dict(request.inputs or {}),
            max_sections=self._max_sections,
        )
        # Search-only path never calls the LLM — it returns raw matches.
        if action == "search":
            return _build_search_response(self.id, request, context)

        prompt = self._prompt_builder.build(context)
        chat_response = self._invoke_runtime(prompt, request)
        return _build_ai_response(
            self.id, request, action=action,
            context=context, prompt=prompt, chat=chat_response,
            baseline_confidence=self.metadata.confidence_baseline,
        )

    # ── ai runtime wiring ──
    def _invoke_runtime(self, prompt: BuiltPrompt, request: BrainRequest) -> ChatResponse:
        runtime = self._runtime_override or get_runtime()
        temperature = _coerce_float(
            request.inputs.get("temperature"), self._default_temperature,
        )
        max_tokens = _coerce_int(
            request.inputs.get("max_tokens"), self._default_max_tokens,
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
    brain_id: str, request: BrainRequest, context: CompanyContext,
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
            f"company_brain search returned {len(matches)} section(s)"
            f" for query='{context.question or '(none)'}'"
        ],
        metadata={"sources": _sources_from_sections(context.sections)},
    )


def _build_ai_response(
    brain_id: str, request: BrainRequest, *,
    action: str, context: CompanyContext, prompt: BuiltPrompt,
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
                f"company_brain failed to reach provider={chat.provider} "
                f"model={chat.model}: {chat.error}"
            ],
            metadata={
                "provider": chat.provider,
                "model": chat.model,
                "latency_ms": chat.latency_ms,
                "sources": sources,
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
            f"company_brain answered action='{action}' with "
            f"{len(context.sections)} grounded section(s) via "
            f"{chat.provider}/{chat.model}"
        ],
        metadata={
            "provider": chat.provider,
            "model": chat.model,
            "latency_ms": chat.latency_ms,
            "input_tokens": chat.usage.input_tokens,
            "output_tokens": chat.usage.output_tokens,
            "cost_usd": chat.cost_usd,
            "cached": chat.cached,
            "sources": sources,
        },
    )
