# CLI, Loopback HTTP API & Unified Python SDK Reference

## 1. CLI Commands (`python3 -m rebbeca --data-dir <PATH> ...` or `rebbeca`)

| Subcommand | Arguments | Description |
| --- | --- | --- |
| `health` | `—` | Verifies SQLite WAL database and `PRAGMA quick_check` |
| `register` | `<project>` | Creates `0700` workspace under `<data-dir>/projects/<project>` |
| `verify-json` | `<project> <fixture> <required_key>` | Descriptor-safe JSON contract check + SHA-256 event log |
| `submit` | `<project> <fixture> <required_key>` | Enqueues a verification objective in `portable_objectives` |
| `run-next` | `—` | Executes next objective under exclusive `flock` |
| `objectives` | `—` | Lists up to 100 recent objectives |
| `analyze` | `<target_dir>` | Runs deterministic AST complexity, duplicate, polling & security sweep |
| `extensions` | `—` | Lists registered `ExtensionContract` descriptors and narrowed capabilities |
| `assurance-record` | `<target_id> <source_url> <notes> <fixture_sha256>` | Appends verified observation atomically to `assurance-observations.json` |
| `assurance-list` | `—` | Lists recorded assurance observations |
| `research-catalog` | `<name> <source_type> <license_type> <purpose>` | Registers reference source provenance in `research-catalog.json` |
| `research-list` | `—` | Lists cataloged research sources |
| `scheduler-list` | `—` | Lists recurring tasks in `scheduler.sqlite3` |
| `select-model` | `[--provider P] [--stage S] [--attempt N] [--policy]` | Computes dynamic `(model, variant, effort, thinking_budget, reason)` or active policy |
| `status-html` | `[--lang es|en]` | Renders standalone accessible HTML5 status view |
| `serve-status` | `[--lang es|en] [--port N]` | Serves authenticated loopback HTTP dashboard (`/` & `/api/v1/objectives`) |

---

## 2. Unified Python Modules

- `rebbeca.cognitive_core.CognitiveCore`: 6 memory types, `store_memory`, `retrieve_memories`, `compile_context`, `apply_owner_correction`, `consolidate_experience`, `validate_decision_proposal`, `decide_deterministic`, `record_event`, `reconstruct_executive_state`, `consistent_backup`, `redact_secrets`.
- `rebbeca.optimizer`: `analyze_python_source`, `analyze_directory`, `profile_sqlite_queries`, `evaluate_native_technology`, `OptimizationLedger`.
- `rebbeca.extensions`: `ExtensionContract`, `ExtensionRegistry`, `build_default_registry`, `narrow_capabilities`, `evaluate_hardware_capability`.
- `rebbeca.identity`: `canonical_project`, `project_scope`, `is_consolidated_component`, `consolidation_summary`.
- `rebbeca.assurance`: `AssuranceEngine`.
- `rebbeca.research`: `ResearchCatalog`, `ResearchQuarantine`.
- `rebbeca.migration`: `migrate_records_json_to_sqlite`.
- `rebbeca.scheduler`: `PortableScheduler`.
- `rebbeca.model_selector`: `assess_task_profile`, `select_model_strategy`, `get_selection_policy_snapshot`.
- `rebbeca.objectives`, `rebbeca.verification`, `rebbeca.status_page`, `rebbeca.status_server`.

### Loopback HTTP Endpoints (`serve-status`)
- `GET /api/v1/objectives` — Recent local verification objectives.
- `GET /api/v1/auth/providers` — Provider login and credential readiness.
- `GET /api/v1/model-selector/policy` — Active model, variant, effort, and quota-pacing policy.
- `GET /api/v1/model-selector/decide?provider=...&stage=...&attempt=...` — Evaluate selection decision on demand.
- `GET /api/agents` & `POST /api/agents` — List, create, update, clear thread, or delete specialized agents (`rebbeca.agents.AgentStore`).
- `GET /api/chat?agent=<id>` & `POST /api/chat` — Read or post messages inside an agent’s isolated thread.
