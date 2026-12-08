# Changelog

All notable changes to KLØRTEK REBBECA are documented in this file.
This project follows [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-08

### Added
- Complete English and Spanish (`es-ES`) onboarding documentation: `README.md`, `README.es.md`, `docs/GETTING_STARTED.md`, `docs/GUIA_INICIO.md`, `docs/CLI_AND_API.md`, `docs/DEPLOYMENT.md`, and `docs/TROUBLESHOOTING.md`.
- Standard Python packaging (`pyproject.toml`) exposing the `rebbeca` console entry point with zero external runtime dependencies.
- Non-root container image definition (`Dockerfile`) with isolated `0700` data directory and healthcheck.
- Runnable zero-setup demonstration script (`examples/quickstart.py`) and fixture (`examples/sample_settings.json`).
- Legal attribution (`NOTICE`) and expanded end-to-end CLI, installer, and loopback API test coverage.

### Changed
- Updated `install.py` to copy full documentation, packaging metadata, legal files, and examples cleanly during isolated installations.
- Updated `rebbeca.__version__` to `0.2.0`.

## [0.1.0] - 2026-12-08

### Added
- Initial public release of KLØRTEK REBBECA under the MIT License (`LICENSE`).
- `rebbeca.cognitive_core`: SQLite WAL + FTS5 persistent memory engine (`working`, `episodic`, `semantic`, `procedural`, `prospective`, `reflective`), trust/sensitivity boundaries, prompt-injection defense, secret redaction, deterministic Tier-0 decision validator, and consistent online SQLite backups.
- `rebbeca.objectives`, `rebbeca.verification`, `rebbeca.status_page`, and `rebbeca.status_server`.
- Portable unit tests, signed provenance attestation, and isolated installer (`install.py`).
