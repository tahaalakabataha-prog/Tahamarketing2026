from typing import Any, Dict, List

from .intent_detector import IntentDetector
from .task_models import TaskClassification, TaskEntity


class TaskClassifier:
    def __init__(self, intent_detector: IntentDetector):
        self.intent_detector = intent_detector

    def classify(self, payload: Dict[str, Any], capability_hints: List[str] | None = None) -> TaskClassification:
        normalized_text = self._build_normalized_text(payload)
        intent = self.intent_detector.detect(normalized_text, payload, capability_hints)
        task_type = self._task_type_from_intent(intent.primary_intent)
        entities = self._extract_entities(payload)
        reasoning = [f"تم تصنيف المهمة كنمط {task_type}", *intent.reasoning]
        return TaskClassification(
            task_type=task_type,
            primary_intent=intent.primary_intent,
            detected_entities=entities,
            normalized_text=normalized_text,
            capability_hints=capability_hints or [],
            reasoning=reasoning,
            payload_snapshot=payload,
        )

    def _build_normalized_text(self, payload: Dict[str, Any]) -> str:
        values: List[str] = []
        for value in payload.values():
            if isinstance(value, list):
                values.extend(str(item) for item in value)
            elif value is not None:
                values.append(str(value))
        text = " ".join(values).lower()
        return (
            text.replace("أ", "ا")
            .replace("إ", "ا")
            .replace("آ", "ا")
            .replace("ة", "ه")
            .replace("ى", "ي")
        )

    def _extract_entities(self, payload: Dict[str, Any]) -> List[TaskEntity]:
        entities: List[TaskEntity] = []
        for key in ["sector", "business_size", "current_offer", "focus_area", "objective"]:
            value = payload.get(key)
            if value:
                entities.append(TaskEntity(entity_type=key, value=str(value), source="payload"))
        for need in payload.get("needs", []):
            entities.append(TaskEntity(entity_type="need", value=str(need), source="payload.needs"))
        for constraint in payload.get("constraints", []):
            entities.append(TaskEntity(entity_type="constraint", value=str(constraint), source="payload.constraints"))
        return entities

    def _task_type_from_intent(self, intent: str) -> str:
        if intent.startswith("growth"):
            return "growth"
        if intent.startswith("sales"):
            return "sales"
        if intent.startswith("campaign"):
            return "campaign"
        if intent.startswith("content"):
            return "content"
        if intent.startswith("customer"):
            return "customer"
        if intent.startswith("market"):
            return "market"
        if intent.startswith("recommendation"):
            return "recommendation"
        return "general"
