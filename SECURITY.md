# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.2.x` | Active security updates |
| `0.1.x` | Critical fixes only (upgrade to `0.2.0`) |

## Reporting a Vulnerability

Please report suspected vulnerabilities privately via GitHub Security Advisories instead of opening a public issue:

- Advisory URL: <https://github.com/klortekhq/rebbeca/security/advisories>

Include a concise description, reproduction steps, affected module or CLI subcommand, and impact.

## Security Model & Guarantees

REBBECA enforces defense-in-depth by default:

1. **Strict directory and database ownership checks (`rebbeca/__main__.py`)**:
   - The `--data-dir` path must live **outside** the source tree, be owned by the current user, and use permissions `0700`.
   - Symlinks on `--data-dir`, `state.sqlite3`, `-wal`, `-shm`, `-journal`, project files, or locks are rejected.
2. **File-descriptor `O_NOFOLLOW` verification (`rebbeca/verification.py`)**:
   - Opens project fixtures strictly with `O_NOFOLLOW`, `O_NONBLOCK`, regular-file checks (`st_nlink == 1`), and a `1 MiB` size ceiling.
3. **Crash-safe queue locking (`rebbeca/objectives.py`)**:
   - Uses `fcntl.flock(..., LOCK_EX | LOCK_NB)` on an `0600` regular lock file owned by the current UID.
4. **Loopback-only authenticated HTTP API (`rebbeca/status_server.py`)**:
   - Binds strictly to `127.0.0.1`, validates the `Host` header, requires an installation-specific random `operator.token` (`0600`, `32..128` URL-safe characters), uses constant-time `secrets.compare_digest`, and sends `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, and strict CSP headers.
5. **Memory isolation & secret redaction (`rebbeca/cognitive_core.py`)**:
   - Redacts API keys, provider tokens, Telegram tokens, and PEM private keys before storing memories, blocks prompt-injection / policy-bypass payloads (`PolicyViolationError`), and rejects unauthorized executive policy mutation.
6. **Zero telemetry / zero external billing**:
   - Makes no outbound network calls and never activates paid APIs.
