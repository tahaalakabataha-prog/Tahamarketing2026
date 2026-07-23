"""
Company Brain — execution layer.

Turns the existing knowledge file `knowledge/brains/company-brain.md`
(plus its declared supporting documents under `knowledge/company/`)
into a runnable brain that:

    · loads knowledge from disk (read-only, never rewrites)
    · indexes it into searchable sections
    · builds dynamic per-request context
    · builds a grounded prompt for AI Runtime
    · answers via AI Runtime (real provider execution)
    · registers itself with Executive (via Brain Framework mirror)

Public entrypoints:
    · `CompanyBrain`                       — the brain class
    · `register_company_brain(manager)`    — installer used by server
    · `default_brain`                      — process-wide instance getter
"""
from __future__ import annotations

from .brain import CompanyBrain, COMPANY_BRAIN_ID
from .context import CompanyContextBuilder, CompanyContext
from .index import CompanyKnowledgeIndex, KnowledgeSection
from .loader import CompanyKnowledgeLoader, LoadedDocument
from .prompts import CompanyPromptBuilder
from .registration import (
    default_brain,
    register_company_brain,
    reset_default_brain,
)

__all__ = [
    "COMPANY_BRAIN_ID",
    "CompanyBrain",
    "CompanyContext",
    "CompanyContextBuilder",
    "CompanyKnowledgeIndex",
    "CompanyKnowledgeLoader",
    "CompanyPromptBuilder",
    "KnowledgeSection",
    "LoadedDocument",
    "default_brain",
    "register_company_brain",
    "reset_default_brain",
]
