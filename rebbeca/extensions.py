"""Typed extension contracts, optional integrations, and monotonic capability narrowing for Rebbeca."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import shutil
import sys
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

FORBIDDEN_PERMISSIONS = frozenset({
    "host_docker_socket",
    "root_exec",
    "unrestricted_shell",
    "privilege_escalation",
    "host_namespace",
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
    """Typed security and budget boundary for every Rebbeca subsystem and optional integration."""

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
    supported_platforms: tuple[str, ...] = ("linux", "windows", "macos")
    permissions: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()
    resource_requirements: dict[str, Any] = field(default_factory=lambda: {"max_ram_mib": 128})
    config_schema: dict[str, Any] = field(default_factory=dict)
    health_state: str = "HEALTHY"
    security_boundaries: tuple[str, ...] = ("no_host_docker_socket", "no_privilege_escalation")
    recovery_behavior: str = "FAIL_CLOSED_DISABLE_EXTENSION"
    enabled: bool = True

    def validate(self) -> list[str]:
        issues: list[str] = []
        if not self.extension_id:
            issues.append("EMPTY_EXTENSION_ID")
        if self.cost_usd_max > 0.0:
            issues.append("NON_ZERO_BUDGET_FORBIDDEN")
        unknown = set(self.capabilities) - AUTHORIZED_CAPABILITIES
        if unknown:
            issues.append(f"UNKNOWN_CAPABILITIES:{sorted(unknown)}")
        forbidden = set(self.permissions) & FORBIDDEN_PERMISSIONS
        if forbidden:
            issues.append(f"FORBIDDEN_PERMISSIONS:{sorted(forbidden)}")
        if "escalate" in {p.lower() for p in self.permissions}:
            issues.append("PRIVILEGE_ESCALATION_FORBIDDEN")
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
            supported_platforms=self.supported_platforms,
            permissions=tuple(p for p in self.permissions if p not in FORBIDDEN_PERMISSIONS),
            dependencies=self.dependencies,
            resource_requirements=dict(self.resource_requirements),
            config_schema=dict(self.config_schema),
            health_state=self.health_state,
            security_boundaries=self.security_boundaries,
            recovery_behavior=self.recovery_behavior,
            enabled=self.enabled,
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
    """In-memory registry of verified Rebbeca built-in and optional extension contracts."""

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
            "enabled_count": sum(1 for c in items if c.enabled),
            "extensions": [
                {
                    "id": c.extension_id,
                    "kind": c.kind,
                    "status": c.status,
                    "enabled": c.enabled,
                    "supported_platforms": list(c.supported_platforms),
                    "capabilities": list(c.capabilities),
                    "permissions": list(c.permissions),
                    "dependencies": list(c.dependencies),
                    "resource_requirements": dict(c.resource_requirements),
                    "health_state": c.health_state,
                    "security_boundaries": list(c.security_boundaries),
                    "recovery_behavior": c.recovery_behavior,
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
            description="Offline research source indexer and read-only quarantine",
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


def build_optional_integrations_registry(enabled_ids: tuple[str, ...] | list[str] = ()) -> ExtensionRegistry:
    """Declare optional external adapters (ALL disabled by default, zero resident footprint when off)."""
    enabled_set = {str(x).strip() for x in enabled_ids if str(x).strip()}
    plat_now = "windows" if sys.platform.startswith("win") else ("macos" if sys.platform == "darwin" else "linux")
    specs = (
        ("optional.telegram", "messaging", "Telegram Bot notifications & owner command bridge", ("ui_verification",), ("httpx_urllib",), True),
        ("optional.github", "vcs", "GitHub repository sync & release automation", ("deterministic_check", "independent_review"), ("git",), True),
        ("optional.gitlab", "vcs", "GitLab repository sync & CI bridge", ("deterministic_check", "independent_review"), ("git",), True),
        ("optional.mcp", "protocol", "Model Context Protocol stdio/loopback server adapter", ("deterministic_check",), (), False),
        ("optional.docker", "container", "Container lifecycle inspection via CLI without mounting host socket to LLM workers", ("deterministic_check",), ("docker",), False),
        ("optional.podman", "container", "Rootless Podman container inspection adapter", ("deterministic_check",), ("podman",), False),
        ("optional.media_server", "workload_guard", "Optional external media playback admission probe (Jellyfin/Plex/Emby)", ("deterministic_check",), (), False),
        ("optional.external_providers", "ai_provider", "Optional configured external AI provider APIs", ("independent_review",), (), True),
    )
    reg = ExtensionRegistry()
    for ext_id, kind, desc, caps, deps, needs_net in specs:
        is_en = ext_id in enabled_set or ext_id.replace("optional.", "") in enabled_set
        missing_bins = [d for d in deps if d in {"git", "docker", "podman"} and not shutil.which(d)]
        reg.register(
            ExtensionContract(
                extension_id=ext_id,
                kind=kind,
                description=desc,
                capabilities=narrow_capabilities(list(caps)),
                requires_network=needs_net,
                dependencies=deps,
                required_binaries=tuple(d for d in deps if d in {"git", "docker", "podman"}),
                status="OPTIONAL_ENABLED" if is_en else "OPTIONAL_DISABLED",
                enabled=is_en,
                health_state=("DISABLED_ZERO_RESOURCE" if not is_en else ("DEGRADED_MISSING_DEP" if missing_bins else "READY")),
                metadata={"current_platform": plat_now, "missing_binaries": missing_bins},
                resource_requirements={"max_ram_mib": 64 if is_en else 0},
                config_schema={"enabled": {"type": "boolean", "default": False}},
            )
        )
    return reg
