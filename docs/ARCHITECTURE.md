# REBBECA Portable Core Architecture

KLØRTEK REBBECA extracts its runtime-agnostic primitives into five pure-Python standard-library modules under `rebbeca/`:

## Modules Overview

| Module | Responsibility |
| --- | --- |
| `rebbeca.cognitive_core` | Persistent SQLite WAL + FTS5 cognitive memory, scope governance, secret redaction, deterministic Tier-0 decision validator, and online consistent backups. |
| `rebbeca.objectives` | Durable local objective queue (`portable_objectives`) protected by non-blocking `fcntl.flock` locking for crash-safe resumption. |
| `rebbeca.verification` | Bounded descriptor-safe JSON verification (`O_NOFOLLOW`, `1 MiB` ceiling, SHA-256 digest evidence recording). |
| `rebbeca.status_page` | Zero-JS accessible HTML5 generator (`es` and `en`) for static exports and live status views. |
| `rebbeca.status_server` | Loopback-only (`127.0.0.1`) Basic-Auth `http.server` exposing `/` and `/api/v1/objectives`. |

---

## SQLite Storage & FTS5 Design

`CognitiveCore` manages a single WAL database (`state.sqlite3`) with strict security PRAGMAs (`trusted_schema=OFF`, `foreign_keys=ON`, `synchronous=FULL`):

1. **`executive_identity` & `executive_events`**: Immutable executive precedence policy (`attempt_policy_mutation()` blocks unauthorized modification) and append-only idempotent event log.
2. **`memories` & `memories_fts`**: Six scoped memory categories indexed automatically by SQLite `fts5` triggers (`memories_ai`, `memories_ad`, `memories_au`), tracking `evidence_status`, `sensitivity`, `trust_level`, `revision`, and optional `valid_until` TTLs.
3. **`owner_scope_decisions` & `scope_decision_audits`**: Structured `MUST` / `MUST_NOT` rules per project for pre-execution and post-write compliance checks.
4. **`portable_objectives`**: Persistent task states (`pending` -> `verified` | `failed`).

---

## Security & Reliability Guarantees

- **No symlink confusion**: `data_root()` and `verify_json()` inspect path components with `os.O_NOFOLLOW`, verify `st_nlink == 1`, and enforce UID matching + `0700`/`0600` modes.
- **No blind crash replay**: `objectives.lock` serializes workers cleanly without polling storms, while `run_next()` only updates queue state after deterministic verification finishes.
- **Lethal-trifecta defense**: Untrusted memories (`UNTRUSTED_EXTERNAL`) are excluded from default retrieval (`include_untrusted=False`), injection patterns raise `PolicyViolationError`, and tokens are scrubbed before persistence.
