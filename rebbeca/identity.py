"""Canonical portfolio and component identity resolution for KLORTEK Rebbeca."""
from __future__ import annotations

import re

REBBECA_PROJECT = "Rebbeca"
REBBECA_COMPONENTS = frozenset({
    "ai-infra",
    "assurance",
    "control-center",
    "core",
    "paperclip-legacy",
    "platform-assurance",
    "rebbeca",
    "research",
    "services",
})


def canonical_project(project_id: str, extra_aliases: dict[str, str] | None = None) -> str:
    """Resolve legacy component aliases cleanly to their canonical project identifier."""
    clean = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(project_id or "").strip()).lower()
    if clean in REBBECA_COMPONENTS:
        return REBBECA_PROJECT
    if extra_aliases and clean in extra_aliases:
        return extra_aliases[clean]
    return clean or REBBECA_PROJECT


def is_consolidated_component(project_id: str, extra_aliases: dict[str, str] | None = None) -> bool:
    clean = str(project_id or "").strip().lower()
    return clean in REBBECA_COMPONENTS or bool(extra_aliases and clean in extra_aliases)


def project_scope(project_id: str) -> tuple[str, ...]:
    if canonical_project(project_id) == REBBECA_PROJECT:
        return (REBBECA_PROJECT, *sorted(REBBECA_COMPONENTS))
    return (canonical_project(project_id),)


def consolidation_summary() -> dict[str, object]:
    return {
        "canonical_project": REBBECA_PROJECT,
        "rebbeca_components": sorted(REBBECA_COMPONENTS),
    }
