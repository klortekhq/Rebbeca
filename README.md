<p align="center">
  <img src="assets/rebbeca-logo.svg" alt="Rebbeca" width="420">
</p>

<h1 align="center">Rebbeca</h1>

<p align="center">
  <strong>Universal Self-Hosted Autonomous Engineering Platform · Pure Python 3.11+ Standard Library · Cross-Platform (Linux, Windows, macOS, Containers) · SQLite WAL + FTS5 · MIT License</strong><br>
  <a href="README.es.md">Leer en español (es-ES)</a> ·
  <a href="docs/GETTING_STARTED.md">Getting Started</a> ·
  <a href="docs/COMPATIBILITY_MATRIX.md">Compatibility Matrix</a> ·
  <a href="docs/CLI_AND_API.md">CLI &amp; API Reference</a> ·
  <a href="docs/DEPLOYMENT.md">Deployment</a>
</p>

---

**Rebbeca** (`v0.7.0`) is a portable, hardware-adaptive autonomous engineering platform built on Python's standard library and SQLite WAL + FTS5. It runs offline with **zero cloud accounts, zero telemetry by default, zero third-party packages, and zero environment-specific assumptions**.

### Universal Portability Highlights (`v0.7.0`)
- **Portable Configuration & Storage (`rebbeca.config`):** Clean separation of `data_dir`, `models_dir`, `workspace_dir`, `backups_dir`, and `cache_dir` using platform-native defaults (`XDG_DATA_HOME`, `%LOCALAPPDATA%`, macOS `Application Support`), environment overrides (`REBBECA_*`), and versioned config migrations.
- **Automatic Hardware Discovery & Adaptive Profiles (`rebbeca.hardware`):** Probes OS, distro/container/WSL environment, CPU architecture & SIMD (`AVX2`, `AVX-512`, `NEON`), RAM, GPUs (`NVIDIA`, `AMD`, `Intel`, `Apple Silicon`), NPUs, and derives one of 8 safe resource profiles (`ultra_light` through `distributed`).
- **Backend-Neutral Local Inference (`rebbeca.local_llm`):** Discovers native inference kernels (`llama.cpp`, `ik_llama.cpp`, `mistral.rs`, `Candle`, `MLX`, `ONNX Runtime GenAI`, `OpenVINO`, `TensorRT-LLM`, `bitnet.cpp`, `llamafile`) and serving frameworks (`Ollama`, `LocalAI`, `vLLM`, `SGLang`), exposes the stable `local-default` alias, verifies GGUF SHA-256 checksums, and blocks non-loopback substitution in offline mode.
- **Universal Protected Workloads & Lifecycle (`rebbeca.lifecycle`):** Protects user-defined essential services (`media_server`, `database`, `storage`, `game`, etc.), generates non-privileged service units (`systemd`, `launchd`, Windows Task Scheduler, Docker/Podman Compose, Unraid boot), and provides SHA-256-verified online upgrade snapshots and atomic rollback.
- **Optional Zero-Footprint Integrations (`rebbeca.extensions`):** Built-in contracts for Telegram, GitHub, GitLab, MCP, Docker/Podman, media servers, and external AI providers—all **disabled by default** with strict permission boundaries (no host Docker socket).

---

## Documentation Index

| Guide | Purpose |
| --- | --- |
| [Getting Started (EN)](docs/GETTING_STARTED.md) | Install and run your first verified workflow from zero |
| [Guía de Inicio (ES)](docs/GUIA_INICIO.md) | Guía completa paso a paso en español (es-ES) |
| [Compatibility Matrix](docs/COMPATIBILITY_MATRIX.md) | OS, hardware, profile, and inference backend support matrix |
| [Extensions & Integrations](docs/EXTENSIONS.md) | Optional integrations and strict permission boundaries |
| [Upgrades & Recovery](docs/UPGRADE_AND_RECOVERY.md) | Online backup snapshots, verification & atomic rollback |
| [CLI, HTTP API & Python SDK](docs/CLI_AND_API.md) | CLI subcommands, loopback HTTP API routes & Python modules |
| [Self-Hosted Deployment](docs/DEPLOYMENT.md) | Native Linux, Unraid, Windows, macOS, Docker & backups |

---

## Quickstart in 60 Seconds

### Option A — Instant end-to-end demo

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python examples/quickstart.py
```

### Option B — Universal Installation & Hardware Discovery

```sh
# Dry-run 14-step hardware & storage inspection (zero system mutations)
python install.py --dry-run --json ./rebbeca-stage

# Install into a clean application directory and initialize storage
python install.py ./rebbeca-app --init-db --offline

# Inspect detected hardware, adaptive profile & recommended local-default model
python -m rebbeca hardware
python -m rebbeca profile
python -m rebbeca local-llm
python -m rebbeca doctor
```

---

## Voluntary Support

If Rebbeca helps your engineering workflow, optional support is available via `.github/FUNDING.yml` (`klortekhq` on Buy Me a Coffee). Core offline functionality never requires payment or external accounts.

## License & Notice

MIT License — see [LICENSE](LICENSE), [NOTICE](NOTICE), and [SECURITY.md](SECURITY.md).
