<p align="center">
  <img src="assets/rebbeca-logo.svg" alt="Rebbeca" width="420">
</p>

<h1 align="center">Rebbeca</h1>

<p align="center">
  <strong>Plataforma Unificada Autohospedada · Python 3.11+ Biblioteca Estándar · SQLite WAL + FTS5 · Licencia MIT</strong><br>
  <a href="README.md">Read in English</a> ·
  <a href="docs/GUIA_INICIO.md">Guía de Inicio</a> ·
  <a href="docs/CLI_AND_API.md">CLI y API</a> ·
  <a href="docs/DEPLOYMENT.md">Despliegue</a>
</p>

---

**Rebbeca** (`v0.6.0`) integra en un **único repositorio sin dependencias externas** el núcleo cognitivo SQLite WAL + FTS5, la cola determinista de objetivos, el analizador y optimizador continuo AST/SQLite, los contratos tipados de extensiones, el registro de aseguramiento, el catálogo/migración offline, el planificador recurrente y la API/panel autenticado en loopback.

Funciona completamente en local con **cero cuentas en la nube, cero telemetría y cero librerías de terceros**.


- **Selección autónoma de modelo, variante y esfuerzo (`rebbeca.model_selector`):** Elige dinámicamente proveedor/modelo, variante (`economy`/`balanced`/`flagship`) y esfuerzo interno de razonamiento (`low`..`max` y `thinkingBudget`) según fase, complejidad, reintentos/RCA y margen de cuota.
- **Logins de proveedores desde la interfaz web (`serve-status`):** Guarda claves o inicia sesión OAuth/Device-Code directamente desde el navegador (`rebbeca.provider_auth`) sin usar CLI.

---

## Índice de documentación

| Guía | Contenido |
| --- | --- |
| [Guía de Inicio (ES)](docs/GUIA_INICIO.md) | Puesta en marcha paso a paso en español (es-ES) desde cero |
| [Getting Started (EN)](docs/GETTING_STARTED.md) | Guía equivalente en inglés |
| [CLI, API HTTP y SDK Python](docs/CLI_AND_API.md) | Todos los comandos CLI, rutas HTTP y los 12 módulos Python |
| [Arquitectura y Seguridad](docs/ARCHITECTURE.md) | Arquitectura unificada, esquema SQLite WAL + FTS5 y guardias |
| [Despliegue en Producción](docs/DEPLOYMENT.md) | Despliegue Linux (`/opt/rebbeca`, `/var/lib/rebbeca`), `systemd`, Docker y backups |
| [Solución de Problemas y FAQ](docs/TROUBLESHOOTING.md) | Solución exacta a errores de permisos, FTS5, `operator.token` y bloqueos |

---

## Inicio rápido en 60 segundos

### Opción A — Demostración integral instantánea

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python3 examples/quickstart.py
```

`examples/quickstart.py` ejecuta de principio a fin `health`, `register`, `verify-json`, `submit`, `run-next`, `objectives`, `status-html`, `CognitiveCore` (FTS5 + `consistent_backup`), `optimizer.analyze_directory`, `assurance.AssuranceEngine`, `research.ResearchCatalog` y `extensions` en un directorio temporal aislado.

### Opción B — Flujo manual completo por CLI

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
python3 -m rebbeca --data-dir "$DATA" status-html --lang es > "$DATA/status.html"
```

### Opción C — Panel y API HTTP local autenticada

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang es
```

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Módulos unificados incluidos (`rebbeca/`)

| Módulo | Función |
| --- | --- |
| `rebbeca.cognitive_core` | Memoria de 6 tipos en SQLite WAL + FTS5, alcance vinculante, redacción de secretos, validador Tier-0 y `consistent_backup` |
| `rebbeca.objectives` | Cola local protegida con `flock` y reanudación segura tras caídas |
| `rebbeca.verification` | Verificación SHA-256 de contratos JSON con `O_NOFOLLOW` |
| `rebbeca.optimizer` | Analizador AST (complejidad, duplicados, *polling*, seguridad), perfilador `EXPLAIN QUERY PLAN`, matriz nativa y `OptimizationLedger` |
| `rebbeca.extensions` | Contratos tipados `ExtensionContract`, `ExtensionRegistry` y estrechamiento monotónico `narrow_capabilities` |
| `rebbeca.identity` | Resolución canónica de identidad y componentes consolidados |
| `rebbeca.assurance` | Registro atómico de observaciones verificadas con SHA-256 |
| `rebbeca.research` | Catálogo de fuentes técnicas y cuarentena de solo lectura `0444` |
| `rebbeca.migration` | Migrador offline JSON/Base64 a SQLite preservando integridad SHA-256 |
| `rebbeca.scheduler` | Planificador determinista por intervalos respaldado en SQLite |
| `rebbeca.model_selector` | Selección autónoma de modelo, variante, esfuerzo de razonamiento interno y ritmo de cuota |
| `rebbeca.status_page` / `status_server` | Panel HTML5 accesible y API HTTP en `127.0.0.1` |

---

## Apoya el proyecto

[![Apoya a Rebbeca en Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee es el canal oficial de KLØRTEK para donaciones voluntarias. Las aportaciones apoyan el desarrollo continuo de código abierto, las nuevas funciones, las mejoras de seguridad y estabilidad, la documentación y la sostenibilidad del proyecto a largo plazo. Rebbeca sigue siendo libre y de código abierto bajo la [Licencia MIT](LICENSE). Las aportaciones son opcionales y el acceso a las funciones es el mismo para todo el mundo.
