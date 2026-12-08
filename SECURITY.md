# Security Policy

## Reporting a Vulnerability

Please report security issues privately to the KLØRTEK / REBBECA maintainers rather than opening a public issue.

## Security Boundaries of This Candidate Package

- Isolated SQLite persistence (`cognitive-core.sqlite3`) with secret-pattern redaction helpers.
- Read-only telemetry HTTP status endpoints bound cleanly without writing operational control state.
- No bundled credentials, tokens, private NAS runtime state, or third-party provider workarounds.
- Candidate artifacts remain private (`PRIVATE_ONLY`) until licensing and signed independent review are completed.
