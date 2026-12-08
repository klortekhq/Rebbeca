# REBBECA Portable Core Architecture

This isolated portable package extracts the clean, non-secret core primitives of REBBECA:

1. **`rebbeca.cognitive_core`**: SQLite + FTS5 persistent memory engine tracking `semantic`, `episodic`, and `procedural` knowledge entries with explicit sensitivity classification (`PUBLIC`, `INTERNAL`, `SECRET`), evidence states (`VERIFIED`, `PROPOSED`, `RETIRED`), and secret redaction.
2. **`rebbeca.objectives`**: Structured objective state model and deterministic acceptance primitives.
3. **`rebbeca.verification`**: Self-contained local verification harness helpers.
4. **`rebbeca.status_page` / `rebbeca.status_server`**: Read-only localhost status reporting using Python stdlib `http.server`.

Single execution authority, license provenance (`LICENSE`/`NOTICE`), and signed independent release attestation remain mandatory gates prior to any public release.
