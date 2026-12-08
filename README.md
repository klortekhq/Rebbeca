<p align="center">
  <img src="assets/rebbeca-logo.svg" alt="Rebbeca" width="420">
</p>

<h1 align="center">Rebbeca</h1>

<p align="center">
  <strong>Unified Self-Hosted Engineering Platform · Pure Python 3.11+ Standard Library · SQLite WAL + FTS5 · MIT License</strong><br>
  <a href="README.es.md">Leer en español (es-ES)</a> ·
  <a href="docs/GETTING_STARTED.md">Getting Started</a> ·
  <a href="docs/CLI_AND_API.md">CLI &amp; API Reference</a> ·
  <a href="docs/DEPLOYMENT.md">Deployment</a>
</p>

---

**Rebbeca** (`v0.6.0`) consolidates the KLØRTEK cognitive core, deterministic verification queue, AST/SQLite continuous optimizer, typed extension contracts, assurance ledger, offline research/migration tools, recurring scheduler, and loopback HTTP status dashboard into a **single zero-dependency repository**.

It runs completely offline with **zero cloud accounts, zero telemetry, and zero third-party packages**.


- **Autonomous Model, Variant & Reasoning Effort Selection (`rebbeca.model_selector`):** Dynamically picks model family, variant (`economy`/`balanced`/`flagship`), and internal reasoning effort (`low`..`max` / Gemini `thinkingBudget`) by stage, complexity, retry/RCA escalation, and quota headroom.
- **Specialized Single-Purpose Agents (`rebbeca.agents`):** Create and run dedicated task-focused agents alongside the general coordinator, each with isolated conversation history and effort controls.
- **Web UI Provider Logins (`serve-status`):** Configure provider API keys or trigger browser OAuth/device-code logins directly from the loopback Web UI (`rebbeca.provider_auth`) without CLI interaction.

---

## 

| Guide | Purpose |
| --- | --- |
| [Getting Started (EN)](docs/GETTING_STARTED.md) | Install and run your first verified workflow from zero |
| [Guía de Inicio (ES)](docs/GUIA_INICIO.md) | Guía completa paso a paso en español (es-ES) |
| [CLI, HTTP API & Python SDK](docs/CLI_AND_API.md) | All CLI subcommands, HTTP API routes, and all 12 Python modules |
| [Architecture & Security Model](docs/ARCHITECTURE.md) | Unified architecture, SQLite WAL + FTS5 schema, optimizer & capability guards |
| [Self-Hosted Deployment](docs/DEPLOYMENT.md) | Production Linux layout (`/opt/rebbeca`, `/var/lib/rebbeca`), `systemd`, Docker & backups |
| [Troubleshooting & FAQ](docs/TROUBLESHOOTING.md) | Exact resolutions for permissions, FTS5, `operator.token`, and locks |

---

## Quickstart in 60 Seconds

### Option A — Instant end-to-end demo

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python3 examples/quickstart.py
```

`examples/quickstart.py` exercises `health`, `register`, `verify-json`, `submit`, `run-next`, `objectives`, `status-html`, `CognitiveCore` (FTS5 + `consistent_backup`), `optimizer.analyze_directory`, `assurance.AssuranceEngine`, `research.ResearchCatalog`, and `extensions` in an isolated temp directory.

### Option B — Full manual CLI walkthrough

```sh
DATA="$(mktemp -d)"
chmod 0700 "$DATA"

python3 -m rebbeca --data-dir "$DATA" health
python3 -m rebbeca --data-dir "$DATA" register example
printf '{"enabled":true,"service":"example"}\n' > "$DATA/projects/example/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" submit example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" analyze ./rebbeca
python3 -m rebbeca --data-dir "$DATA" extensions
python3 -m rebbeca --data-dir "$DATA" status-html --lang en > "$DATA/status.html"
```

### Option C — Loopback HTTP Status Dashboard & API

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang en
```

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Included Unified Modules (`rebbeca/`)

| Module | Capability |
| --- | --- |
| `rebbeca.cognitive_core` | SQLite WAL + FTS5 6-type memory, scope governance, secret redaction, Tier-0 policy validator, online `consistent_backup` |
| `rebbeca.objectives` | `flock`-protected local objective queue (`submit`, `run_next`, crash-resumable state) |
| `rebbeca.verification` | Descriptor-safe (`O_NOFOLLOW`) SHA-256 JSON contract verification |
| `rebbeca.optimizer` | AST complexity/duplicate/polling/security scanner, SQLite `EXPLAIN QUERY PLAN` profiler, tech ROI gate, `OptimizationLedger` |
| `rebbeca.extensions` | Typed `ExtensionContract`, `ExtensionRegistry`, and monotonic `narrow_capabilities` |
| `rebbeca.identity` | Canonical portfolio & consolidated component alias resolution |
| `rebbeca.assurance` | Atomic SHA-256 verification observation ledger |
| `rebbeca.research` | Reference provenance catalog & `0444` read-only quarantine |
| `rebbeca.migration` | Offline Base64/JSON-to-SQLite migration preserving SHA-256 integrity |
| `rebbeca.scheduler` | SQLite-backed deterministic interval scheduler |
| `rebbeca.agents` | Dedicated specialized agents with isolated SQLite threads, instructions, and effort preferences |
| `rebbeca.model_selector` | Autonomous dynamic model, variant, internal reasoning effort & quota-pacing selector |
| `rebbeca.status_page` / `status_server` | Accessible HTML5 generator & authenticated `127.0.0.1` HTTP API |

---

## Support the Project

[![Support Rebbeca on Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee is the official KLØRTEK channel for voluntary donations. Contributions support ongoing open-source development, new features, documentation, security improvements, and long-term sustainability. Rebbeca remains free and open source under the [MIT License](LICENSE). Contributions are optional and have no effect on access to features.
