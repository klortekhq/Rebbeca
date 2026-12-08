# Changelog

All notable changes to Rebbeca are documented in this file.
This project follows [Semantic Versioning](https://semver.org/).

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
