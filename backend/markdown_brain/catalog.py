"""
Markdown-Driven Brain — Catalogue.

Static, declarative catalogue that maps every known brain markdown
file in `knowledge/brains/` to its `BrainConfig`. Callers can build
custom configs at any time — this catalogue is just a convenient
zero-config starting point for `register_all_brains_from_directory`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from executive import BrainCapability

from brain_framework.contracts import BrainPriorityTier

from .config import BrainConfig


@dataclass(frozen=True)
class KnownBrainEntry:
    """One catalogue row — links a spec filename to a curated config."""
    spec_filename: str
    brain_id: str
    name: str
    specialty: str
    priority: BrainPriorityTier
    capabilities: List[BrainCapability]
    keywords: List[str]
    tags: List[str]

    def to_config(self) -> BrainConfig:
        return BrainConfig(
            brain_id=self.brain_id,
            name=self.name,
            spec_filename=self.spec_filename,
            specialty=self.specialty,
            priority=self.priority,
            capabilities=list(self.capabilities),
            keywords=list(self.keywords),
            tags=list(self.tags),
        )


# ── curated catalogue ─────────────────────────────────────────────────────
# Each entry mirrors the role declared inside the corresponding
# markdown file in `/app/knowledge/brains/`. Adding a new domain brain
# is a one-liner: add a new KnownBrainEntry and drop the .md file.
KNOWN_BRAINS: List[KnownBrainEntry] = [
    KnownBrainEntry(
        spec_filename="customer-brain.md",
        brain_id="customer_brain",
        name="Customer Brain",
        specialty="customer segments, needs, motivations, objections, journey",
        priority=BrainPriorityTier.P1,
        capabilities=[
            BrainCapability(id="customer_understanding", name="Customer Understanding"),
            BrainCapability(id="customer_segments", name="Customer Segments"),
            BrainCapability(id="objection_analysis", name="Objection Analysis"),
            BrainCapability(id="customer_context", name="Customer Context"),
        ],
        keywords=["customer", "عميل", "segments", "احتياجات"],
        tags=["core", "customer"],
    ),
    KnownBrainEntry(
        spec_filename="market-brain.md",
        brain_id="market_brain",
        name="Market Brain",
        specialty="market analysis, competitors, seasons, trends, opportunities",
        priority=BrainPriorityTier.P1,
        capabilities=[
            BrainCapability(id="market_analysis", name="Market Analysis"),
            BrainCapability(id="competitor_monitoring", name="Competitor Monitoring"),
            BrainCapability(id="seasonal_awareness", name="Seasonal Awareness"),
            BrainCapability(id="opportunity_detection", name="Opportunity Detection"),
        ],
        keywords=["market", "سوق", "منافسين", "competitors", "trends"],
        tags=["core", "market"],
    ),
    KnownBrainEntry(
        spec_filename="content-brain.md",
        brain_id="content_brain",
        name="Content Brain",
        specialty="content strategy, planning, generation, quality control",
        priority=BrainPriorityTier.P1,
        capabilities=[
            BrainCapability(id="content_planning", name="Content Planning"),
            BrainCapability(id="content_generation", name="Content Generation"),
            BrainCapability(id="brand_voice_enforcement", name="Brand Voice Enforcement"),
            BrainCapability(id="content_review", name="Content Review"),
        ],
        keywords=["content", "محتوى", "posts", "منشورات", "الكتابة"],
        tags=["core", "content"],
    ),
    KnownBrainEntry(
        spec_filename="sales-brain.md",
        brain_id="sales_brain",
        name="Sales Brain",
        specialty="sales pipeline, offer building, deal qualification, closing",
        priority=BrainPriorityTier.P1,
        capabilities=[
            BrainCapability(id="deal_qualification", name="Deal Qualification"),
            BrainCapability(id="offer_building", name="Offer Building"),
            BrainCapability(id="objection_handling", name="Objection Handling"),
            BrainCapability(id="sales_forecast", name="Sales Forecast"),
        ],
        keywords=["sales", "مبيعات", "صفقات", "offers", "عروض"],
        tags=["core", "sales"],
    ),
    KnownBrainEntry(
        spec_filename="production-brain.md",
        brain_id="production_brain",
        name="Production Brain",
        specialty="production planning, capacity, quality, scheduling",
        priority=BrainPriorityTier.P1,
        capabilities=[
            BrainCapability(id="production_planning", name="Production Planning"),
            BrainCapability(id="capacity_management", name="Capacity Management"),
            BrainCapability(id="quality_control", name="Quality Control"),
            BrainCapability(id="scheduling", name="Scheduling"),
        ],
        keywords=["production", "إنتاج", "طباعة", "تصنيع", "جودة"],
        tags=["core", "production"],
    ),
    KnownBrainEntry(
        spec_filename="executive-brain.md",
        brain_id="executive_brain",
        name="Executive Brain",
        specialty="strategic coordination, decisions, conflict resolution",
        priority=BrainPriorityTier.P0,
        capabilities=[
            BrainCapability(id="strategic_coordination", name="Strategic Coordination"),
            BrainCapability(id="decision_making", name="Decision Making"),
            BrainCapability(id="conflict_resolution", name="Conflict Resolution"),
            BrainCapability(id="performance_oversight", name="Performance Oversight"),
        ],
        keywords=["executive", "قيادة", "قرارات", "استراتيجية", "التنسيق"],
        tags=["core", "executive", "supreme"],
    ),
]

_BY_FILENAME: Dict[str, KnownBrainEntry] = {e.spec_filename: e for e in KNOWN_BRAINS}
_BY_BRAIN_ID: Dict[str, KnownBrainEntry] = {e.brain_id: e for e in KNOWN_BRAINS}


def catalog_config_for(*, spec_filename: Optional[str] = None,
                       brain_id: Optional[str] = None) -> Optional[BrainConfig]:
    """Look up a `BrainConfig` for a known catalogue entry."""
    entry: Optional[KnownBrainEntry] = None
    if spec_filename:
        entry = _BY_FILENAME.get(spec_filename)
    if entry is None and brain_id:
        entry = _BY_BRAIN_ID.get(brain_id)
    return entry.to_config() if entry else None
