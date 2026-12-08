# Guía de Inicio Rápido en Español (es-ES) — Rebbeca

## 1. Comprobar requisitos

```sh
python3 --version
python3 -c 'import sqlite3; db=sqlite3.connect(":memory:"); db.execute("CREATE VIRTUAL TABLE t USING fts5(c)"); print("FTS5 OK")'
```

## 2. Clonar y probar Rebbeca

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```

Para instalar de forma aislada en `/opt/rebbeca`:

```sh
python3 install.py /opt/rebbeca
```

## 3. Directorio externo `0700` y flujo completo

```sh
DATA="/var/lib/rebbeca/data"
mkdir -p "$DATA" && chmod 0700 "$DATA"
python3 -m rebbeca --data-dir "$DATA" health
python3 -m rebbeca --data-dir "$DATA" register mi-app
cp examples/sample_settings.json "$DATA/projects/mi-app/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json mi-app settings.json enabled
python3 -m rebbeca --data-dir "$DATA" submit mi-app settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" analyze ./rebbeca
python3 -m rebbeca --data-dir "$DATA" extensions
python3 -m rebbeca --data-dir "$DATA" status-html --lang es > "$DATA/estado.html"
```

## 4. Panel y API HTTP local autenticada

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang es
```

En otra terminal:

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```
