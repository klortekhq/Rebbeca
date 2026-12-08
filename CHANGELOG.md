# Changelog

All notable changes to KLØRTEK Rebbeca are documented in this file.
This project follows [Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-08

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
