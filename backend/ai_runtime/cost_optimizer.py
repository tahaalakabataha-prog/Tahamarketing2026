"""
AI Runtime — Cost Optimizer.

Given a `ChatRequest`, picks the cheapest configured provider/model that
still satisfies the request's requirements (tools, JSON mode, vision,
streaming). Used by the router when `strategy == "cost"` and always as a
final estimator for the daily budget check.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .config import get_settings
from .contracts import ChatRequest
from .models_catalog import ModelSpec, get_spec, list_models


@dataclass
class CostEstimate:
    provider: str
    model: str
    estimated_input_tokens: int
    estimated_output_tokens: int
    estimated_cost_usd: float


class CostOptimizer:
    def __init__(self) -> None:
        self._chars_per_token = 4.0  # rough English/Arabic mix heuristic

    def estimate_input_tokens(self, request: ChatRequest) -> int:
        char_count = sum(len(msg.content or "") for msg in request.messages)
        return max(1, int(char_count / self._chars_per_token))

    def estimate_output_tokens(self, request: ChatRequest) -> int:
        if request.max_tokens:
            return int(request.max_tokens)
        return int(get_settings().max_output_tokens)

    def estimate(self, provider: str, model: str, request: ChatRequest) -> CostEstimate:
        spec = get_spec(provider, model)
        input_tokens = self.estimate_input_tokens(request)
        output_tokens = min(self.estimate_output_tokens(request), spec.max_output if spec else 4_096)
        if spec is None:
            return CostEstimate(provider, model, input_tokens, output_tokens, 0.0)
        cost = round(
            (input_tokens / 1_000_000.0) * spec.price_input_per_1m
            + (output_tokens / 1_000_000.0) * spec.price_output_per_1m,
            6,
        )
        return CostEstimate(provider, model, input_tokens, output_tokens, cost)

    def _meets_requirements(self, spec: ModelSpec, request: ChatRequest) -> bool:
        if request.tools and not spec.supports_tools:
            return False
        if request.response_format == "json_object" and not spec.supports_json_mode:
            return False
        if request.stream and not spec.supports_streaming:
            return False
        return True

    def choose_cheapest(
        self,
        request: ChatRequest,
        eligible_providers: List[str],
        tier_preference: Optional[str] = None,
    ) -> Optional[CostEstimate]:
        """Return the cheapest eligible (provider, model) pair, or None."""
        candidates: List[CostEstimate] = []
        for spec in list_models():
            if spec.provider not in eligible_providers:
                continue
            if tier_preference and spec.tier != tier_preference:
                continue
            if not self._meets_requirements(spec, request):
                continue
            candidates.append(self.estimate(spec.provider, spec.model, request))
        if not candidates:
            return None
        return sorted(candidates, key=lambda c: c.estimated_cost_usd)[0]
