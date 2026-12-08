# CLI, Loopback HTTP API & Python SDK Reference

## 1. CLI Reference

Entry point:

```sh
python3 -m rebbeca --data-dir <PATH> <SUBCOMMAND> [OPTIONS]
# or after pip install:
rebbeca --data-dir <PATH> <SUBCOMMAND> [OPTIONS]
```

| Subcommand | Arguments | Purpose | Example output |
| --- | --- | --- | --- |
| `health` | `—` | Initializes DB and checks SQLite integrity (`PRAGMA quick_check`) | `{"mode": "local", "status": "ok"}` |
| `register` | `<project>` | Creates `0700` workspace under `<data-dir>/projects/<project>` (`[a-z][a-z0-9-]{0,62}`) | `{"project": "app", "workspace": "..."}` |
| `verify-json` | `<project> <fixture> <required_key>` | Safely reads JSON fixture (`<= 1 MiB`, `O_NOFOLLOW`) and asserts `<required_key>` exists | `{"sha256": "...", "status": "verified"}` |
| `submit` | `<project> <fixture> <required_key>` | Queues a verification objective in `portable_objectives` (`state='pending'`) | `{"id": "...", "project": "app", "state": "pending"}` |
| `run-next` | `—` | Claims oldest `pending` objective under `objectives.lock` (`flock`) and verifies it | `{"id": "...", "state": "verified"}` / `{"state": "idle"}` |
| `objectives` | `—` | Lists up to 100 recent objectives ordered newest first | `[{"id": "...", "project": "app", "state": "verified"}]` |
| `status-html` | `[--lang es|en]` | Prints self-contained accessible HTML5 status page to stdout | HTML5 document |
| `serve-status` | `[--lang es|en] [--port N]` | Serves authenticated HTTP dashboard & JSON API strictly on `127.0.0.1` | `{"listen": "127.0.0.1", "port": 8765}` |

Exit codes:
- `0` on success.
- `2` on validation, permission, missing key, or security policy error.

---

## 2. Loopback HTTP API (`serve-status`)

Prerequisites inside `--data-dir`:
- `operator.token`: regular file (`st_nlink == 1`), mode `0600`, owned by the running UID, containing `32..128` characters matching `[A-Za-z0-9_-]`.

Request constraints:
- Listens strictly on `127.0.0.1` (default port `8765`; pass `--port 0` to auto-assign an ephemeral free port).
- `Host` header must match `127.0.0.1` or `127.0.0.1:<port>` (otherwise HTTP `400`).
- Authentication: HTTP Basic Auth with username `operator` and password from `operator.token` (checked via `secrets.compare_digest`, otherwise HTTP `401`).

Endpoints:
- `GET /` → `200 OK` (`text/html; charset=utf-8`): localized HTML status view (`--lang es` or `--lang en`).
- `GET /api/v1/objectives` → `200 OK` (`application/json`): `{"objectives": [{"id": "...", "project": "...", "state": "..."}]}`.

Security response headers sent on every response:
- `Cache-Control: no-store`
- `X-Content-Type-Options: nosniff`
- `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'`

---

## 3. Python SDK Reference

### `rebbeca.cognitive_core.CognitiveCore`

```python
from rebbeca.cognitive_core import CognitiveCore, PolicyViolationError, redact_secrets
```

- **`CognitiveCore(db_path: Path | str)`**:
  - Configures SQLite WAL (`PRAGMA journal_mode=WAL`, `PRAGMA synchronous=FULL`, `PRAGMA trusted_schema=OFF`, `PRAGMA foreign_keys=ON`), creates/upgrades tables + `memories_fts` (`fts5`), sets `0600` file permissions.
- **`store_memory(*, memory_type, project_id, content, source_uri, evidence_status="PROPOSED", sensitivity="INTERNAL", trust_level="TRUSTED_INTERNAL", valid_until=None, artifact_hash=None)`**:
  - Memory types: `"working"`, `"episodic"`, `"semantic"`, `"procedural"`, `"prospective"`, `"reflective"`.
  - Evidence states: `"PROPOSED"`, `"VERIFIED"`, `"STALE"`, `"CONTRADICTED"`, `"RETIRED"`.
  - Automatically rejects prompt-injection patterns (`PolicyViolationError`) and redacts embedded secret shapes via `redact_secrets()`.
- **`retrieve_memories(*, project_id, query="", include_unverified=False, include_stale=False, include_untrusted=False, memory_types=None, limit=8)`**:
  - Ranked lexical retrieval backed by FTS5 + validity window + trust filter. Returns empty list or safe fallback when query punctuation cannot be parsed directly by FTS5.
- **`compile_context(*, project_id, query="", task_id=None, token_budget=1600)`**:
  - Builds a token-budgeted context dict containing executive identity, verified memories, and active owner scope rules (`must` / `must_not`).
- **`apply_owner_correction(old_memory_id, corrected_content, source_uri="owner://correction")`**:
  - Marks the superseded memory `CONTRADICTED` and stores the corrected `VERIFIED` replacement with `revision + 1`.
- **`consolidate_experience(now_ts=None)`**:
  - Retires expired entries (`valid_until <= now`) cleanly without losing audit history.
- **`validate_decision_proposal(proposal, task_state)`** / **`decide_deterministic(task_state)`**:
  - Tier-0 deterministic executive policy validator (`DELEGATE`, `DEFER`, `ASK`, `REVIEW`, `RECONCILE`, `NOOP`), guaranteeing `$0.00` budget and authorized capability allowlist checks.
- **`record_event(event_type, project_id, payload, *, task_id=None, event_id=None)`** & **`reconstruct_executive_state()`**:
  - Append-only idempotent event ledger enabling crash reconstruction.
- **`consistent_backup(dst_path: Path)`**:
  - Uses SQLite's online `Connection.backup()` API safely while WAL writers may be active, enforcing mode `0600` on the backup.

### `rebbeca.objectives` & `rebbeca.verification`

- **`init_queue(core)`**, **`submit(core, project, fixture, key)`**, **`run_next(core, directory)`**, **`list_recent(core)`**
- **`verify_json(core, directory, project, fixture, required_key, *, task_id=None)`**
