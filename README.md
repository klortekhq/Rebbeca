# KLØRTEK REBBECA

[Leer en español (es-ES)](README.es.md)

**REBBECA** (`v0.2.0`, MIT License) is a self-hosted, zero-dependency Python 3.11+ engineering memory core, deterministic objective queue, local verification runtime, and authenticated status API backed by SQLite WAL + FTS5.

It runs completely offline with **zero cloud accounts, zero telemetry, and zero external dependencies** (`stdlib` only).

---

## Documentation Index

| Guide | Purpose |
| --- | --- |
| [Getting Started (EN)](docs/GETTING_STARTED.md) | Install, verify prerequisites, and run your first project workflow in 2 minutes |
| [Guía de Inicio (ES)](docs/GUIA_INICIO.md) | Guía completa paso a paso en español (es-ES) desde cero |
| [CLI, HTTP API & Python SDK](docs/CLI_AND_API.md) | Every CLI command, JSON schema, HTTP endpoint, and Python class/method |
| [Architecture & Security Model](docs/ARCHITECTURE.md) | SQLite schema, 6 memory types, Tier-0 decision engine, locking, and security invariants |
| [Self-Hosted Deployment](docs/DEPLOYMENT.md) | Production layout (`/opt/rebbeca`, `/var/lib/rebbeca`), `systemd` unit, Docker, backups, upgrades |
| [Troubleshooting & FAQ](docs/TROUBLESHOOTING.md) | Solutions for permission checks, FTS5 errors, `operator.token`, and host validation |

---

## Quickstart in 60 Seconds

### Option A — Run immediately after cloning

```sh
git clone https://github.com/klortekhq/rebbeca.git
cd rebbeca
python3 examples/quickstart.py
```

`examples/quickstart.py` creates a temporary `0700` data directory, verifies SQLite FTS5, registers a sample project, validates a JSON fixture, runs an objective through the deterministic queue, stores & searches cognitive memory, creates an online backup, and prints every result.

### Option B — Full manual CLI workflow

```sh
# 1. Create a secure external data directory (required mode: 0700, outside the repo)
DATA="$(mktemp -d)"
chmod 0700 "$DATA"

# 2. Check database and FTS5 health
python3 -m rebbeca --data-dir "$DATA" health

# 3. Register a project and write a JSON configuration fixture
python3 -m rebbeca --data-dir "$DATA" register example
printf '{"enabled":true,"service":"example"}\n' > "$DATA/projects/example/settings.json"

# 4. Run a direct JSON contract check
python3 -m rebbeca --data-dir "$DATA" verify-json example settings.json enabled

# 5. Enqueue an objective, execute it with locking, and inspect queue history
python3 -m rebbeca --data-dir "$DATA" submit example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" objectives

# 6. Export a self-contained static HTML dashboard (Spanish or English)
python3 -m rebbeca --data-dir "$DATA" status-html --lang en > "$DATA/status.html"
```

### Option C — Loopback HTTP Status Server & API

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang en
```

In a second terminal:

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Installation Options

| Method | Command | When to use |
| --- | --- | --- |
| **Isolated directory installer** | `python3 install.py /opt/rebbeca` | Clean self-hosted deployments with zero extra build tools |
| **Python package (`pip`)** | `pip install .` | Installs the global `rebbeca` CLI command and importable `rebbeca` package |
| **Docker container** | `docker build -t rebbeca:0.2.0 .` | Isolated non-root runtime with built-in healthcheck |
| **Source checkout** | `python3 -m rebbeca --data-dir ...` | Development, testing, or embedding in existing Python tools |

Requirements: Linux (or POSIX environment with `fcntl`), Python `>= 3.11`, and SQLite compiled with `FTS5`.

---

## Python API Example (`CognitiveCore`)

```python
from contextlib import closing
from pathlib import Path
from rebbeca.cognitive_core import CognitiveCore

with closing(CognitiveCore(Path("/var/lib/rebbeca/state.sqlite3"))) as core:
    core.store_memory(
        memory_type="procedural",
        project_id="my-service",
        content="Always run FTS5 healthcheck before serving status endpoints.",
        source_uri="runbook://ops/health",
        evidence_status="VERIFIED",
    )
    hits = core.retrieve_memories(project_id="my-service", query="FTS5 healthcheck", limit=5)
    print(hits[0]["content"])
    core.consistent_backup(Path("/var/lib/rebbeca/backups/state-snapshot.sqlite3"))
```

---

## Running Tests

```sh
python3 -m unittest discover -s tests -v
```

---

## Scope & Edition Overview

The public `klortekhq/rebbeca` release ships the self-contained, zero-dependency **Portable Core** (`rebbeca.cognitive_core`, `rebbeca.objectives`, `rebbeca.verification`, `rebbeca.status_page`, `rebbeca.status_server`, CLI, installer, Docker, and full docs). Multi-host daemons and environment-specific NAS/hardware integrations remain outside this portable distribution so anyone can run REBBECA cleanly on standard Linux systems without private infrastructure dependencies.

---

## Support the Project

[![Support REBBECA on Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee is the official KLØRTEK channel for voluntary donations. Contributions support ongoing open-source development, new features, documentation, security improvements, and long-term sustainability. REBBECA remains free and open source under the [MIT License](LICENSE). Contributions are optional and have no effect on access to features.
