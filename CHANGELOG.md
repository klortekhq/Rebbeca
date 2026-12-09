# Changelog

All notable changes to Rebbeca are documented in this file.
This project follows [Semantic Versioning](https://semver.org/).

## [0.7.0] - 2026-12-09

### Added
- Universal cross-platform core separation (`rebbeca.config`, `rebbeca.hardware`, `rebbeca.local_llm`, `rebbeca.lifecycle`) with zero KLORTEK-specific dependencies or private paths.
- Portable XDG / Windows `%LOCALAPPDATA%` / macOS `Application Support` storage resolution (`--data-dir` optional on CLI) and versioned settings migration.
- Hardware discovery (`OS`, CPU SIMD, RAM, NVIDIA/AMD/Intel/Apple GPUs, NPU, cgroups/containers) and 8 adaptive resource profiles (`ultra_light` to `distributed`) with safe override clamping.
- Backend-neutral local inference discovery (`llama.cpp`, `ik_llama.cpp`, `mistral.rs`, `Candle`, `MLX`, `ONNX Runtime GenAI`, `OpenVINO`, `TensorRT-LLM`, `bitnet.cpp`, `llamafile`, `Ollama`, `LocalAI`, `vLLM`, `SGLang`), `local-default` alias, SHA-256 artifact checks, and strict loopback offline enforcement.
- Universal `ProtectedWorkloadPolicy`, cross-platform service specs (`systemd`, `launchd`, Windows Task Scheduler, Docker/Podman Compose, Unraid), online upgrade snapshots + SHA-256/`PRAGMA integrity_check` verification + atomic rollback.
- Optional integrations registry (`rebbeca.extensions.build_optional_integrations_registry`, disabled by default with `FORBIDDEN_PERMISSIONS` escalation guard).
- Universal installer flags (`--dry-run`, `--init-db`, `--offline`, `--generate-service`, `--yes-download`, `--json`), `docker-compose.yml`, `SBOM.json`, `docs/COMPATIBILITY_MATRIX.md`, `docs/EXTENSIONS.md`, `docs/UPGRADE_AND_RECOVERY.md`, and cross-platform GitHub Actions CI matrix (`ubuntu-latest`, `windows-latest`, `macos-latest` + Docker smoke).

## [0.6.1] - 2026-12-08

### Added
- Per-agent AI provider routing configuration (`allowed_providers` in `rebbeca.agents.AgentStore` + `/api/agents` + Web UI selector for all, single, or custom subset of providers and optional model override).
- Safe ephemeral test container guard and cleanup helper (`rebbeca.docker_cleanup`) ensuring temporary test containers are removed while user containers remain untouched.

## [0.6.0] - 2026-12-08

### Added
- Dedicated single-purpose specialized agents alongside the primary general coordinator (`rebbeca.agents.AgentStore`), each with its own SQLite-persisted conversation thread, custom instructions, default workspace, effort preference, and queue permission.
- Loopback HTTP routes `GET/POST /api/agents` and `GET/POST /api/chat` in `status_server` plus interactive Agents panel in `status_page`.

## [0.5.0] - 2026-12-08

### Added
- Autonomous dynamic selection engine (`rebbeca.model_selector`) for model, variant (`economy`/`balanced`/`flagship`), and internal reasoning effort (`low`/`medium`/`high`/`xhigh`/`max` and Gemini `thinkingBudget`), with deterministic retry/RCA escalation and quota-headroom pacing.
- CLI subcommand `rebbeca select-model` (with `--policy` inspection and task-level simulation).
- Authenticated loopback API routes `/api/v1/model-selector/policy` and `/api/v1/model-selector/decide`, plus Autonomous Model Selection section in `status_page.render()`.

## [0.4.0] - 2026-12-08

### Added
- Unified all core platform subsystems directly inside `rebbeca/`:
  - `rebbeca.identity`: canonical component & portfolio resolution (`canonical_project`, `project_scope`).
  - `rebbeca.extensions`: typed `ExtensionContract`, `ExtensionRegistry`, and monotonic `narrow_capabilities`.
  - `rebbeca.optimizer`: deterministic AST complexity/duplicate/polling/security analyzer, read-only SQLite `EXPLAIN QUERY PLAN` profiler, `NO_REWRITE_WITHOUT_MEASURED_BENEFIT` native tech evaluator, and verifier-gated `OptimizationLedger`.
  - `rebbeca.assurance`: atomic verification observation recorder (consolidated from `platform-assurance`).
  - `rebbeca.research`: source provenance catalog and read-only `0444` quarantine (consolidated from `research`).
  - `rebbeca.migration`: offline SHA-256-verified JSON/Base64-to-SQLite migrator (consolidated from `paperclip-legacy`).
  - `rebbeca.scheduler`: SQLite-persisted recurring task scheduler (`PortableScheduler`).
- Custom vector SVG logo (`assets/rebbeca-logo.svg`, `assets/rebbeca-mark.svg`) embedded in `README.md` and `README.es.md`.
- Expanded CLI commands (`analyze`, `extensions`, `assurance-record`, `assurance-list`, `research-catalog`, `research-list`, `scheduler-list`).
- Consolidated branding around **Rebbeca** and canonical repository `https://github.com/klortekhq/Rebbeca`.

## [0.2.0] - 2026-12-08

### Added
- Bilingual EN/ES onboarding docs (`docs/`), `pyproject.toml`, `Dockerfile`, `NOTICE`, and `examples/quickstart.py`.

## [0.1.0] - 2026-12-08

### Added
- Initial public release under the MIT License (`LICENSE`).
