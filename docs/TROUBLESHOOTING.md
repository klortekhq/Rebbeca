# Troubleshooting & FAQ

| Error message / Symptom | Exact Cause | Resolution |
| --- | --- | --- |
| `ValueError: Use a dedicated data directory outside the source tree.` | `--data-dir` points inside the cloned/installed REBBECA directory. | Choose an external path such as `/var/lib/rebbeca/data` or a temp dir (`mktemp -d`). |
| `ValueError: The data directory must belong to this user and have mode 0700.` | Directory permissions are broader (e.g., `0755`) or owned by a different UID. | Run `chmod 0700 <DATA_DIR>` and verify ownership matches the process user (`chown`). |
| `ValueError: The data directory contains an unsafe database file.` | `state.sqlite3` (or `-wal`/`-shm`/`-journal`) is a symlink, hardlink (`nlink > 1`), or wrong UID. | Remove symlinks/extra hardlinks and keep a single regular SQLite file owned by the operator UID. |
| `ValueError: operator.token must be a regular file owned by the operator with mode 0600.` | `operator.token` missing or readable by group/others (`0644`). | Recreate with `(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")`. |
| `ValueError: operator.token must contain a random URL-safe token of at least 32 characters.` | Token shorter than 32 chars or contains disallowed punctuation/spaces. | Generate with Python `secrets.token_urlsafe(32)`. |
| HTTP `400 Invalid host.` on `serve-status` | Request `Host` header is not `127.0.0.1` or `127.0.0.1:<port>`. | Query via `http://127.0.0.1:8765` (not `localhost` unless proxied with `Host: 127.0.0.1:8765`). |
| `SQLite FTS5 is required.` in `install.py` | Python's linked `libsqlite3` was built without `ENABLE_FTS5`. | Use standard distribution Python 3.11+ or official `python:3.12-slim` container. |
| `{"state": "busy"}` returned by `run-next` | Another `rebbeca run-next` process currently holds `objectives.lock`. | Wait briefly and rerun `run-next`; concurrent corruption is prevented automatically. |
| `Missing required key` (`failed`) during `verify-json` / `run-next` | JSON fixture parsed cleanly, but the specified `required_key` was absent or empty. | Inspect the JSON file under `<DATA_DIR>/projects/<project>/` and ensure the target key is present. |
