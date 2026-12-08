# Guía de Inicio Rápido en Español (es-ES)

Esta guía explica paso a paso cómo instalar, comprobar y poner en marcha **KLØRTEK REBBECA** desde cero en cualquier sistema Linux compatible.

---

## 1. Comprobar requisitos previos

Solo necesitas Python `3.11+` y SQLite con soporte `FTS5` (incluidos por defecto en la mayoría de distribuciones modernas):

```sh
python3 --version
python3 -c 'import sqlite3; db=sqlite3.connect(":memory:"); db.execute("CREATE VIRTUAL TABLE t USING fts5(c)"); print("FTS5 OK")'
```

---

## 2. Descargar e instalar REBBECA

### Opción 1 — Clonar y probar directamente

```sh
git clone https://github.com/klortekhq/rebbeca.git
cd rebbeca
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```

### Opción 2 — Instalación aislada con `install.py`

```sh
python3 install.py /opt/rebbeca
cd /opt/rebbeca
python3 -m rebbeca --help
```

### Opción 3 — Instalación con `pip`

```sh
pip install .
rebbeca --help
```

---

## 3. Preparar el directorio de datos externo (`0700`)

Por seguridad, REBBECA rechaza guardar datos dentro del código fuente y exige que el directorio pertenezca a tu usuario con permisos exactos `0700`:

```sh
DATA="/var/lib/rebbeca/data"
mkdir -p "$DATA"
chmod 0700 "$DATA"
python3 -m rebbeca --data-dir "$DATA" health
```

Salida esperada:

```json
{"mode": "local", "status": "ok"}
```

---

## 4. Registrar un proyecto y validar un fichero JSON

```sh
python3 -m rebbeca --data-dir "$DATA" register mi-proyecto
cp examples/sample_settings.json "$DATA/projects/mi-proyecto/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json mi-proyecto settings.json enabled
```

Si la clave `enabled` existe dentro del JSON, la verificación queda registrada como `verified` junto con el resumen SHA-256 en la base de datos SQLite local (`state.sqlite3`).

---

## 5. Trabajar con la cola de objetivos y el panel web local

```sh
# Encolar objetivo
python3 -m rebbeca --data-dir "$DATA" submit mi-proyecto settings.json enabled

# Procesar el siguiente objetivo pendiente (con bloqueo exclusivo flock)
python3 -m rebbeca --data-dir "$DATA" run-next

# Listar historial reciente
python3 -m rebbeca --data-dir "$DATA" objectives

# Exportar resumen HTML en español
python3 -m rebbeca --data-dir "$DATA" status-html --lang es > "$DATA/estado.html"
```

### Levantar el servidor HTTP local con autenticación

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang es
```

Consulta la API JSON desde otra terminal:

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Siguientes pasos

- Consulta [CLI, HTTP API & Python SDK](CLI_AND_API.md) para usar `CognitiveCore` directamente desde Python.
- Consulta [Despliegue en Producción](DEPLOYMENT.md) para ejecutarlo como servicio `systemd` o en Docker.
