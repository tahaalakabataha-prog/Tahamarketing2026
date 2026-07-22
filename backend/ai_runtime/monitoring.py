"""
AI Runtime — Monitoring, token & cost tracking.

Aggregates per-provider and per-model counters over a rolling window plus
lifetime totals. Thread-safe. Exposed via `/api/ai-runtime/usage`.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, List, Tuple


class TokenUsageTracker:
    """Rolling + lifetime counters for tokens & cost by (provider, model)."""

    def __init__(self, *, window_seconds: int = 3_600):
        self._window_seconds = max(1, int(window_seconds))
        self._events: Deque[Tuple[float, str, str, int, int, float]] = deque()
        self._lifetime_input: Dict[Tuple[str, str], int] = defaultdict(int)
        self._lifetime_output: Dict[Tuple[str, str], int] = defaultdict(int)
        self._lifetime_cost: Dict[Tuple[str, str], float] = defaultdict(float)
        self._lifetime_calls: Dict[Tuple[str, str], int] = defaultdict(int)
        self._daily_cost: Dict[str, float] = defaultdict(float)   # yyyy-mm-dd → USD
        self._lock = threading.Lock()

    def _prune(self) -> None:
        cutoff = time.time() - self._window_seconds
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()

    @staticmethod
    def _today_key(ts: float) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(ts))

    def record(self, *, provider: str, model: str, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
        now = time.time()
        with self._lock:
            self._events.append((now, provider, model, int(input_tokens), int(output_tokens), float(cost_usd)))
            key = (provider, model)
            self._lifetime_input[key] += int(input_tokens)
            self._lifetime_output[key] += int(output_tokens)
            self._lifetime_cost[key] += float(cost_usd)
            self._lifetime_calls[key] += 1
            self._daily_cost[self._today_key(now)] += float(cost_usd)
            self._prune()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            self._prune()
            window_calls: Dict[Tuple[str, str], int] = defaultdict(int)
            window_input: Dict[Tuple[str, str], int] = defaultdict(int)
            window_output: Dict[Tuple[str, str], int] = defaultdict(int)
            window_cost: Dict[Tuple[str, str], float] = defaultdict(float)
            for _ts, provider, model, itok, otok, cost in self._events:
                key = (provider, model)
                window_calls[key] += 1
                window_input[key] += itok
                window_output[key] += otok
                window_cost[key] += cost

            def _rows(source_calls, source_input, source_output, source_cost) -> List[Dict[str, Any]]:
                rows: List[Dict[str, Any]] = []
                for (provider, model), calls in source_calls.items():
                    rows.append({
                        "provider": provider,
                        "model": model,
                        "calls": int(calls),
                        "input_tokens": int(source_input[(provider, model)]),
                        "output_tokens": int(source_output[(provider, model)]),
                        "cost_usd": round(source_cost[(provider, model)], 6),
                    })
                rows.sort(key=lambda item: (item["provider"], item["model"]))
                return rows

            today = self._today_key(time.time())
            return {
                "window_seconds": self._window_seconds,
                "window": _rows(window_calls, window_input, window_output, window_cost),
                "lifetime": _rows(self._lifetime_calls, self._lifetime_input, self._lifetime_output, self._lifetime_cost),
                "daily_cost_usd": {day: round(v, 6) for day, v in sorted(self._daily_cost.items())},
                "cost_today_usd": round(self._daily_cost.get(today, 0.0), 6),
                "totals": {
                    "calls": sum(self._lifetime_calls.values()),
                    "input_tokens": sum(self._lifetime_input.values()),
                    "output_tokens": sum(self._lifetime_output.values()),
                    "cost_usd": round(sum(self._lifetime_cost.values()), 6),
                },
            }

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
            self._lifetime_input.clear()
            self._lifetime_output.clear()
            self._lifetime_cost.clear()
            self._lifetime_calls.clear()
            self._daily_cost.clear()

    def cost_today(self) -> float:
        with self._lock:
            return float(self._daily_cost.get(self._today_key(time.time()), 0.0))


class RuntimeMonitor:
    """Aggregates latency + error rate per provider (rolling window)."""

    def __init__(self, *, window_seconds: int = 3_600):
        self._window_seconds = max(1, int(window_seconds))
        self._events: Deque[Tuple[float, str, bool, float]] = deque()
        self._lock = threading.Lock()

    def record(self, provider: str, *, success: bool, latency_ms: float) -> None:
        with self._lock:
            self._events.append((time.time(), provider, bool(success), float(latency_ms)))
            cutoff = time.time() - self._window_seconds
            while self._events and self._events[0][0] < cutoff:
                self._events.popleft()

    def per_provider(self) -> Dict[str, Dict[str, Any]]:
        result: Dict[str, Dict[str, Any]] = {}
        with self._lock:
            samples_by_provider: Dict[str, List[Tuple[bool, float]]] = defaultdict(list)
            for _ts, provider, success, latency in self._events:
                samples_by_provider[provider].append((success, latency))
        for provider, samples in samples_by_provider.items():
            total = len(samples)
            successes = sum(1 for ok, _l in samples if ok)
            latencies = [latency for _ok, latency in samples]
            latencies.sort()
            result[provider] = {
                "calls": total,
                "success_rate": round(successes / total, 4) if total else 0.0,
                "error_rate": round(1 - (successes / total), 4) if total else 0.0,
                "p50_ms": round(latencies[total // 2], 2) if total else 0.0,
                "p95_ms": round(latencies[max(0, int(total * 0.95) - 1)], 2) if total else 0.0,
                "avg_ms": round(sum(latencies) / total, 2) if total else 0.0,
            }
        return result

    def reset(self) -> None:
        with self._lock:
            self._events.clear()
