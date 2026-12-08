# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.3.x` | Active security updates |
| `0.2.x` | Upgrade to `0.3.0` |

## Reporting a Vulnerability

Please report suspected vulnerabilities privately via GitHub Security Advisories instead of opening a public issue:

- Advisory URL: <https://github.com/klortekhq/Rebbeca/security/advisories>

## Security Model & Guarantees

Rebbeca enforces strict defense-in-depth by default:

1. **External `0700` data directory (`rebbeca/__main__.py`)**: rejects runtime directories inside the source tree, wrong UID, or broader permissions, plus symlink checks on SQLite `-wal`/`-shm`/`-journal` files.
2. **Descriptor-safe JSON verification (`rebbeca/verification.py`)**: opens files with `O_NOFOLLOW`, `O_NONBLOCK`, `st_nlink == 1`, and `1 MiB` ceiling.
3. **Crash-safe queue locking (`rebbeca/objectives.py`)**: serializes workers via `fcntl.flock(..., LOCK_EX | LOCK_NB)`.
4. **Authenticated loopback API (`rebbeca/status_server.py`)**: binds to `127.0.0.1`, validates `Host`, verifies `0600` random `operator.token` via `secrets.compare_digest`, and sends `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, and strict CSP headers.
5. **Memory isolation (`rebbeca/cognitive_core.py`)**: redacts tokens/keys/credentials, rejects injection payloads (`PolicyViolationError`), and prevents unauthorized policy mutation.
6. **Zero telemetry / zero external billing**: zero network dependency and local-only runtime operation.
