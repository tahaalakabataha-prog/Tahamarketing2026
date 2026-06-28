from enum import Enum


class AICapability(str, Enum):
    CHAT = "chat"
    COMPLETION = "completion"
    REASONING = "reasoning"
    EMBEDDING = "embedding"
    VISION = "vision"
    IMAGE_GENERATION = "image_generation"
    SPEECH_TO_TEXT = "speech_to_text"
    TEXT_TO_SPEECH = "text_to_speech"
