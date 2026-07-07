"""
Provider Fallback Manager.

Given an ordered list of candidate providers (produced by the Selector),
the FallbackManager iterates until one succeeds or the list is exhausted.
Independent of the RetryPolicy — retry is per-provider, fallback is
between-provider.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List

from .base import BaseProvider
from .contracts import ProviderRequest, ProviderResponse, ProviderStatus


@dataclass
class FallbackOutcome:
    response: ProviderResponse
    attempts: List[str]  # provider_ids tried in order


class ProviderFallbackManager:
    def __init__(self) -> None:
        pass

    def run(
        self,
        candidates: List[BaseProvider],
        request: ProviderRequest,
        executor: Callable[[BaseProvider, ProviderRequest], ProviderResponse],
    ) -> FallbackOutcome:
        """
        Execute each candidate in order. Skip OFFLINE candidates. Stop on
        first HEALTHY response. Return the last DEGRADED response if all
        candidates fail.
        """
        if not candidates:
            raise ValueError("Fallback candidates list is empty.")

        attempted: List[str] = []
        last_response: ProviderResponse | None = None
        for provider in candidates:
            if provider.status == ProviderStatus.OFFLINE:
                attempted.append(provider.id)
                last_response = ProviderResponse(
                    request_id=request.request_id,
                    provider_id=provider.id,
                    provider=provider.name,
                    capability=request.capability,
                    status=ProviderStatus.OFFLINE,
                    error="skipped: offline",
                )
                continue
            attempted.append(provider.id)
            response = executor(provider, request)
            last_response = response
            if response.status == ProviderStatus.HEALTHY and not response.error:
                return FallbackOutcome(response=response, attempts=attempted)
        assert last_response is not None
        return FallbackOutcome(response=last_response, attempts=attempted)
