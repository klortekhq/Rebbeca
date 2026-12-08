# KLØRTEK REBBECA

[Read in English](README.md)

**REBBECA** (`v0.2.0`, Licencia MIT) es una plataforma autohospedada en Python 3.11+ sin dependencias externas que proporciona un núcleo de memoria cognitiva sobre SQLite WAL + FTS5, una cola determinista de objetivos, un motor de verificación local y una API/panel de estado autenticado en loopback.

Funciona completamente en local, con **cero cuentas en la nube, cero telemetría y cero librerías de terceros** (solo biblioteca estándar de Python).

---

## Índice de documentación

| Guía | Contenido |
| --- | --- |
| [Guía de Inicio (ES)](docs/GUIA_INICIO.md) | Puesta en marcha paso a paso en español (es-ES) desde cero |
| [Getting Started (EN)](docs/GETTING_STARTED.md) | Guía paso a paso equivalente en inglés |
| [CLI, API HTTP y SDK Python](docs/CLI_AND_API.md) | Referencia completa de comandos CLI, endpoints HTTP y API Python |
| [Arquitectura y Seguridad](docs/ARCHITECTURE.md) | Esquema SQLite WAL + FTS5, 6 tipos de memoria, motor determinista y bloqueos |
| [Despliegue en Producción](docs/DEPLOYMENT.md) | Estructura `/opt/rebbeca` y `/var/lib/rebbeca`, unidad `systemd`, Docker y backups |
| [Solución de Problemas y FAQ](docs/TROUBLESHOOTING.md) | Errores frecuentes de permisos `0700`/`0600`, FTS5, tokens y cabeceras HTTP |

---

## Inicio rápido en 60 segundos

### Opción A — Demostración automática tras clonar

```sh
git clone https://github.com/klortekhq/rebbeca.git
cd rebbeca
python3 examples/quickstart.py
```

`examples/quickstart.py` crea un directorio temporal `0700`, comprueba SQLite FTS5, registra un proyecto de prueba, valida un fichero JSON, encola y ejecuta un objetivo con bloqueo seguro, guarda y consulta memoria en `CognitiveCore` y genera un backup consistente.

### Opción B — Flujo completo paso a paso por CLI

```sh
# 1. Crear directorio de datos externo (obligatorio: modo 0700 y fuera del repositorio)
DATA="$(mktemp -d)"
chmod 0700 "$DATA"

# 2. Comprobar estado de la base de datos y soporte FTS5
python3 -m rebbeca --data-dir "$DATA" health

# 3. Registrar un proyecto y crear un fichero JSON de configuración
python3 -m rebbeca --data-dir "$DATA" register example
printf '{"enabled":true,"service":"example"}\n' > "$DATA/projects/example/settings.json"

# 4. Ejecutar verificación determinista de contrato JSON
python3 -m rebbeca --data-dir "$DATA" verify-json example settings.json enabled

# 5. Encolar un objetivo, ejecutarlo y consultar el historial
python3 -m rebbeca --data-dir "$DATA" submit example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" objectives

# 6. Exportar un panel HTML estático autohospedado (es/en)
python3 -m rebbeca --data-dir "$DATA" status-html --lang es > "$DATA/status.html"
```

### Opción C — Servidor HTTP local autenticado

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang es
```

En otra terminal:

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Formas de instalación

| Método | Comando | Cuándo usarlo |
| --- | --- | --- |
| **Instalador aislado** | `python3 install.py /opt/rebbeca` | Despliegues limpios en Linux sin herramientas externas |
| **Paquete Python (`pip`)** | `pip install .` | Instala el comando global `rebbeca` y el paquete importable |
| **Contenedor Docker** | `docker build -t rebbeca:0.2.0 .` | Ejecución aislada con usuario no privilegiado y `HEALTHCHECK` |
| **Clon directo** | `python3 -m rebbeca --data-dir ...` | Desarrollo, pruebas o integración directa en scripts Python |

Requisitos mínimos: sistema POSIX/Linux (con `fcntl`), Python `>= 3.11` y SQLite compilado con `FTS5`.

---

## Ejemplo con la API Python (`CognitiveCore`)

```python
from contextlib import closing
from pathlib import Path
from rebbeca.cognitive_core import CognitiveCore

with closing(CognitiveCore(Path("/var/lib/rebbeca/state.sqlite3"))) as core:
    core.store_memory(
        memory_type="procedural",
        project_id="mi-servicio",
        content="Verificar siempre la integridad FTS5 antes de exponer endpoints.",
        source_uri="runbook://ops/health",
        evidence_status="VERIFIED",
    )
    hits = core.retrieve_memories(project_id="mi-servicio", query="FTS5 endpoints", limit=5)
    print(hits[0]["content"])
    core.consistent_backup(Path("/var/lib/rebbeca/backups/state-snapshot.sqlite3"))
```

---

## Ejecutar la suite de pruebas

```sh
python3 -m unittest discover -s tests -v
```

---

## Alcance de esta distribución pública

La publicación pública `klortekhq/rebbeca` incluye el **núcleo portátil completo** libre de secretos y dependencias (`rebbeca.cognitive_core`, `rebbeca.objectives`, `rebbeca.verification`, `rebbeca.status_page`, `rebbeca.status_server`, CLI, instalador, Dockerfile, ejemplos y documentación bilingüe), listo para ejecutarse en cualquier máquina Linux estándar. Las integraciones privadas ligadas a infraestructura local o hardware concreto permanecen fuera de esta distribución portátil.

---

## Apoya el proyecto

[![Apoya a REBBECA en Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee es el canal oficial de KLØRTEK para donaciones voluntarias. Las aportaciones apoyan el desarrollo continuo de código abierto, las nuevas funciones, las mejoras de seguridad y estabilidad, la documentación y la sostenibilidad del proyecto a largo plazo. REBBECA sigue siendo libre y de código abierto bajo la [Licencia MIT](LICENSE). Las aportaciones son opcionales y el acceso a las funciones es el mismo para todo el mundo.
