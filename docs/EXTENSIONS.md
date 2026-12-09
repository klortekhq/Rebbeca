# Extensions & Optional Integrations

Rebbeca separates its **zero-dependency core** from optional integrations (`rebbeca.extensions`).

## Security Contract

Every extension or integration registers an `ExtensionContract` declaring:
- `capabilities` (monotonically intersected against `AUTHORIZED_CAPABILITIES` via `narrow_capabilities`)
- `supported_platforms`, `permissions`, `dependencies`, `resource_requirements`
- `config_schema`, `health_state`, `security_boundaries`, `recovery_behavior`

Extensions cannot request forbidden privileges (`host_docker_socket`, `root_exec`, `unrestricted_shell`, `privilege_escalation`, `host_namespace`) or non-zero unauthorized budgets.

## Built-in Optional Integrations (Disabled by Default)

Run `python3 -m rebbeca integrations` to inspect all declared adapters (`telegram`, `github`, `gitlab`, `mcp`, `docker`, `podman`, `media_server`, `external_providers`).

When disabled, every integration reports `health_state: "DISABLED_ZERO_RESOURCE"` and consumes zero background threads, sockets, or memory.
