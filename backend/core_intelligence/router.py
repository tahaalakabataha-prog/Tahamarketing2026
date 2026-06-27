from collections import defaultdict
from typing import Dict, List, Set

from .models import RoutingSummary
from .registry import EngineRegistry


class IntelligenceRouter:
    def __init__(self, registry: EngineRegistry):
        self.registry = registry

    def route(self, objective: str, requested_engines: List[str]) -> RoutingSummary:
        scores: Dict[str, int] = defaultdict(int)
        reasoning: Dict[str, List[str]] = defaultdict(list)

        for requested in requested_engines:
            engine_id = self.registry.resolve_alias(requested)
            if engine_id:
                scores[engine_id] += 100
                reasoning[engine_id].append(f"تم طلب المحرك مباشرة: {requested}")

        lowered_objective = objective.lower()
        for engine in self.registry.list_engines():
            for keyword in engine.keywords:
                if keyword.lower() in lowered_objective:
                    scores[engine.engine_id] += 15
                    reasoning[engine.engine_id].append(f"تطابق مع كلمة دلالية: {keyword}")

        if not scores:
            fallback = self.registry.get("company")
            if fallback:
                scores[fallback.engine_id] = 10
                reasoning[fallback.engine_id].append("تم اختيار Company كبوابة افتراضية لغياب دلالات صريحة")

        selected = [engine_id for engine_id, score in sorted(scores.items(), key=lambda item: (-item[1], item[0])) if score > 0]
        expanded = self._expand_dependencies(selected)

        knowledge_files: Set[str] = set()
        final_reasons: List[str] = []
        for engine_id in expanded:
            engine = self.registry.get(engine_id)
            if not engine:
                continue
            knowledge_files.update(engine.knowledge_files)
            if reasoning.get(engine_id):
                final_reasons.append(f"{engine_id}: {'، '.join(reasoning[engine_id])}")
            elif engine.dependencies:
                final_reasons.append(f"{engine_id}: تم ضمه كاعتماد داعم للمحركات المطلوبة")

        return RoutingSummary(
            selected_engines=expanded,
            selected_knowledge_files=sorted(knowledge_files),
            reasoning=final_reasons,
        )

    def _expand_dependencies(self, engine_ids: List[str]) -> List[str]:
        ordered: List[str] = []
        visited: Set[str] = set()

        def visit(current: str) -> None:
            if current in visited:
                return
            visited.add(current)
            engine = self.registry.get(current)
            if not engine:
                return
            for dependency in engine.dependencies:
                visit(dependency)
            ordered.append(current)

        for engine_id in engine_ids:
            visit(engine_id)
        return ordered
