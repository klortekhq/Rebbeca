"""Typed extension contracts and monotonic capability narrowing for Rebbeca."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import shutil
from typing import Any

AUTHORIZED_CAPABILITIES = frozenset({
    "deterministic_check",
    "static_ast_analysis",
    "sqlite_query_profiling",
    "code_optimization_ledger",
    "code_edit_staging",
    "test_runner",
    "independent_review",
    "ui_verification",
    "backup_staging",
    "research_readonly",
    "assurance_recording",
    "migration_offline",
})


def narrow_capabilities(
    requested: tuple[str, ...] | list[str] | set[str],
    *,
    ceiling: frozenset[str] = AUTHORIZED_CAPABILITIES,
) -> tuple[str, ...]:
    """Return sorted intersection against allowed ceiling; capability scope only shrinks."""
    clean = {str(c).strip() for c in requested if str(c).strip()}
    return tuple(sorted(clean & ceiling))


@dataclass(frozen=True)
class ExtensionContract:
    """Typed security and budget boundary for every Rebbeca subsystem."""

    extension_id: str
    kind: str
    description: str
    capabilities: tuple[str, ...]
    read_paths: tuple[str, ...] = ()
    write_paths: tuple[str, ...] = ()
    requires_network: bool = False
    cost_usd_max: float = 0.0
    required_binaries: tuple[str, ...] = ()
    status: str = "BUILTIN_VERIFIED"
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.extension_id:
            issues.append("EMPTY_EXTENSION_ID")
        if self.cost_usd_max > 0.0:
            issues.append("NON_ZERO_BUDGET_FORBIDDEN")
        unknown = set(self.capabilities) - AUTHORIZED_CAPABILITIES
        if unknown:
            issues.append(f"UNKNOWN_CAPABILITIES:{sorted(unknown)}")
        return issues

    def narrowed(self, caller_ceiling: frozenset[str]) -> "ExtensionContract":
        return ExtensionContract(
            extension_id=self.extension_id,
            kind=self.kind,
            description=self.description,
            capabilities=narrow_capabilities(self.capabilities, ceiling=caller_ceiling),
            read_paths=self.read_paths,
            write_paths=self.write_paths,
            requires_network=self.requires_network,
            cost_usd_max=min(self.cost_usd_max, 0.0),
            required_binaries=self.required_binaries,
            status=self.status,
            metadata=dict(self.metadata),
        )


def evaluate_hardware_capability(binary_name: str, extra_paths: tuple[str, ...] = ()) -> dict[str, Any]:
    """Deterministically detect native tool availability without guessing."""
    found = shutil.which(binary_name)
    if not found:
        for cand in extra_paths:
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                found = cand
                break
    return {
        "binary": binary_name,
        "available": bool(found),
        "path": found,
    }


class ExtensionRegistry:
    """In-memory registry of verified built-in Rebbeca extension contracts."""

    def __init__(self) -> None:
        self._contracts: dict[str, ExtensionContract] = {}

    def register(self, contract: ExtensionContract) -> None:
        issues = contract.validate()
        if issues:
            raise ValueError(f"Invalid extension contract {contract.extension_id}: {issues}")
        self._contracts[contract.extension_id] = contract

    def list_contracts(self) -> list[ExtensionContract]:
        return [self._contracts[k] for k in sorted(self._contracts)]

    def snapshot(self) -> dict[str, Any]:
        items = self.list_contracts()
        return {
            "total": len(items),
            "extensions": [
                {
                    "id": c.extension_id,
                    "kind": c.kind,
                    "status": c.status,
                    "capabilities": list(c.capabilities),
                    "requires_network": c.requires_network,
                    "cost_usd_max": c.cost_usd_max,
                }
                for c in items
            ],
        }


def build_default_registry() -> ExtensionRegistry:
    reg = ExtensionRegistry()
    builtins = (
        ExtensionContract(
            extension_id="core.cognitive_memory",
            kind="memory",
            description="SQLite WAL + FTS5 semantic/episodic/procedural memory engine",
            capabilities=narrow_capabilities(["deterministic_check", "backup_staging"]),
        ),
        ExtensionContract(
            extension_id="core.optimization_engine",
            kind="analyzer",
            description="Deterministic AST complexity, duplicate, polling, security & SQLite profiler",
            capabilities=narrow_capabilities(["static_ast_analysis", "sqlite_query_profiling", "code_optimization_ledger"]),
        ),
        ExtensionContract(
            extension_id="core.platform_assurance",
            kind="assurance",
            description="Immutable verification observation and SHA-256 provenance recorder",
            capabilities=narrow_capabilities(["deterministic_check", "assurance_recording"]),
        ),
        ExtensionContract(
            extension_id="core.research_catalog",
            kind="research",
            description="Offline research source indexer and 0444 read-only quarantine",
            capabilities=narrow_capabilities(["research_readonly"]),
        ),
        ExtensionContract(
            extension_id="core.migration_offline",
            kind="migration",
            description="Verifiable JSON/Base64-to-SQLite offline archive migrator",
            capabilities=narrow_capabilities(["deterministic_check", "migration_offline"]),
        ),
    )
    for c in builtins:
        reg.register(c)
    return reg
