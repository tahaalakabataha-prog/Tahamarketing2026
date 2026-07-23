"""
Markdown-Driven Brain Framework.

A generic framework that turns any markdown "brain spec" file
(e.g. `knowledge/brains/customer-brain.md`) into a fully registered,
runnable domain brain — with zero code duplication.

Public surface:
    · MarkdownDrivenBrain          — the base brain class
    · BrainConfig                   — declarative brain description
    · MarkdownKnowledgeLoader       — generic loader
    · MarkdownKnowledgeIndex        — generic searchable index
    · MarkdownContextBuilder        — per-request context assembler
    · MarkdownPromptBuilder         — deterministic prompt assembly
    · register_brain_from_markdown  — one-line brain registration
    · register_all_brains_from_directory — bulk registration
    · build_markdown_brain_router   — mounted FastAPI routes
    · KNOWN_BRAINS                  — default catalogue for /app/knowledge/brains
"""
from __future__ import annotations

from .brain import MarkdownDrivenBrain, DEFAULT_ACTIONS
from .catalog import (
    KNOWN_BRAINS,
    KnownBrainEntry,
    catalog_config_for,
)
from .config import BrainConfig, DEFAULT_SYSTEM_PROMPT_TEMPLATE
from .context import MarkdownContextBuilder, RequestContext
from .index import KnowledgeSection, MarkdownKnowledgeIndex
from .loader import (
    KnowledgeBundle,
    LoadedDocument,
    MarkdownKnowledgeLoader,
    MarkdownKnowledgeLoaderError,
)
from .prompts import BuiltPrompt, MarkdownPromptBuilder
from .registry import (
    RegistrationError,
    default_registered_brains,
    is_registered,
    register_all_brains_from_directory,
    register_brain_from_markdown,
    unregister_brain,
)

__all__ = [
    "BrainConfig",
    "BuiltPrompt",
    "DEFAULT_ACTIONS",
    "DEFAULT_SYSTEM_PROMPT_TEMPLATE",
    "KNOWN_BRAINS",
    "KnowledgeBundle",
    "KnowledgeSection",
    "KnownBrainEntry",
    "LoadedDocument",
    "MarkdownContextBuilder",
    "MarkdownDrivenBrain",
    "MarkdownKnowledgeIndex",
    "MarkdownKnowledgeLoader",
    "MarkdownKnowledgeLoaderError",
    "MarkdownPromptBuilder",
    "RegistrationError",
    "RequestContext",
    "catalog_config_for",
    "default_registered_brains",
    "is_registered",
    "register_all_brains_from_directory",
    "register_brain_from_markdown",
    "unregister_brain",
]
