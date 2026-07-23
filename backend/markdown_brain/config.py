"""
Markdown-Driven Brain — Configuration model.

A `BrainConfig` fully describes a brain that can be built from a
markdown spec file. All fields are declarative — the runtime never
mutates them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from executive import BrainCapability
from brain_framework.contracts import BrainPriorityTier


DEFAULT_SYSTEM_PROMPT_TEMPLATE = (
    "أنت {name} داخل نظام Taha Marketing Brain.\n"
    "الدور: {specialty}\n"
    "قواعد العمل الإلزامية:\n"
    "1) الحقيقة أهم من التوقع — لا تخترع أي معلومة غير موجودة صراحة في المعرفة المزوَّدة.\n"
    "2) إذا كانت المعلومة غير متوفرة في المعرفة أدناه، صرِّح أنها غير متوفرة واقترح رفع الأمر إلى Executive Brain.\n"
    "3) التزم بهوية الشركة وقيمها وتموضعها السوقي وصوت العلامة كما ورد في الوثائق.\n"
    "4) الشركة شريك تسويقي وليست مطبعة فقط — الجودة والموثوقية أولويتان دائمتان.\n"
    "5) عند وجود تعارض بين الوثائق، أشِر إلى التعارض وأوصِ برفعه إلى Executive Brain.\n"
    "6) استشهد بمصادرك عبر إدراج مفاتيح الوثائق (document_key) بين قوسين مربعين، مثال: [company-profile].\n"
    "أجب بلغة السؤال الأصلية (العربية أو الإنجليزية)."
)


@dataclass(frozen=True)
class BrainConfig:
    """
    Declarative description of a markdown-driven brain.

    Everything needed to build a brain from a markdown spec file
    lives here — the framework never consults hard-coded knowledge
    about specific brains.
    """
    # ── identity ──
    brain_id: str                                    # e.g. "customer_brain"
    name: str                                        # display name
    spec_filename: str                               # e.g. "customer-brain.md"

    # ── discovery ──
    project_root: Optional[Path] = None              # defaults to /app
    spec_dir: Path = Path("knowledge/brains")
    default_supporting_paths: List[str] = field(default_factory=list)

    # ── brain metadata ──
    specialty: str = ""
    description: str = ""
    priority: BrainPriorityTier = BrainPriorityTier.P1
    capabilities: List[BrainCapability] = field(default_factory=list)
    supported_actions: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    version: str = "1.0.0"
    confidence_baseline: float = 0.7

    # ── runtime tuning ──
    default_temperature: float = 0.2
    default_max_tokens: int = 800
    max_sections: int = 6
    max_concurrency: int = 2

    # ── prompt customisation ──
    system_prompt: Optional[str] = None              # if set, replaces the default
    action_directives: Optional[dict] = None         # {action: instruction}
    action_topics: Optional[dict] = None             # {action: [topics]}
