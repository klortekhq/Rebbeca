<p align="center">
  <img src="assets/rebbeca-logo.svg" alt="Rebbeca" width="420">
</p>

<h1 align="center">Rebbeca</h1>

<p align="center">
  <strong>Plataforma Universal Autohospedada de Ingeniería Autónoma · Biblioteca Estándar Python 3.11+ · Multiplataforma (Linux, Windows, macOS, Contenedores) · SQLite WAL + FTS5 · Licencia MIT</strong><br>
  <a href="README.md">Read in English</a> ·
  <a href="docs/GUIA_INICIO.md">Guía de Inicio</a> ·
  <a href="docs/COMPATIBILITY_MATRIX.md">Matriz de Compatibilidad</a> ·
  <a href="docs/CLI_AND_API.md">CLI y API</a> ·
  <a href="docs/DEPLOYMENT.md">Despliegue</a>
</p>

---

**Rebbeca** (`v0.7.0`) es una plataforma universal y portable de ingeniería autónoma construida íntegramente sobre la biblioteca estándar de Python y SQLite WAL + FTS5. Funciona en local con **cero cuentas en la nube, cero telemetría por defecto, cero dependencias de terceros y cero rutas o servicios privados acoplados**.

### Novedades de Portabilidad Universal (`v0.7.0`)
- **Almacenamiento y Configuración Portable (`rebbeca.config`):** Separación de `data_dir`, `models_dir`, `workspace_dir`, `backups_dir` y `cache_dir` con rutas nativas por sistema operativo, variables `REBBECA_*` y migración de esquema versionado.
- **Detección Automática de Hardware y Perfiles (`rebbeca.hardware`):** Detecta SO, distribución/contenedor/WSL, arquitectura CPU y SIMD (`AVX2`, `AVX-512`, `NEON`), RAM, GPU (`NVIDIA`, `AMD`, `Intel`, `Apple Silicon`) y NPU, seleccionando automáticamente entre 8 perfiles adaptativos (`ultra_light` hasta `distributed`).
- **Inferencia Local Agnóstica del Motor (`rebbeca.local_llm`):** Detecta kernels nativos y servidores (`llama.cpp`, `ik_llama.cpp`, `mistral.rs`, `Candle`, `MLX`, `ONNX Runtime GenAI`, `OpenVINO`, `TensorRT-LLM`, `bitnet.cpp`, `llamafile`, `Ollama`, `LocalAI`, `vLLM`, `SGLang`), expone el alias estable `local-default`, verifica SHA-256 de modelos e impide sustituciones remotas en modo offline.
- **Protección Universal de Cargas y Ciclo de Vida (`rebbeca.lifecycle`):** Protege servicios críticos elegidos por el usuario, genera definiciones de servicio (`systemd`, `launchd`, Windows Task Scheduler, Docker/Podman Compose, Unraid) y realiza copias previas a actualización con verificación SQLite + SHA-256 y rollback atómico.
- **Integraciones Opcionales sin Consumo en Reposo (`rebbeca.extensions`):** Contratos tipados para Telegram, GitHub, GitLab, MCP, Docker/Podman, servidores multimedia y proveedores externos, todos **deshabilitados por defecto**.

---

## Instalación Universal Rápida

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python install.py --dry-run --json ./rebbeca-stage
python examples/quickstart.py
python -m rebbeca doctor
```

Consulta la [Matriz de Compatibilidad](docs/COMPATIBILITY_MATRIX.md), [Extensiones](docs/EXTENSIONS.md) y [Actualizaciones y Recuperación](docs/UPGRADE_AND_RECOVERY.md) para más detalles.
