# Getting Started with KLØRTEK Rebbeca

## 1. Prerequisites

Python `3.11+` and SQLite with `FTS5`:

```sh
python3 --version
python3 -c 'import sqlite3; db=sqlite3.connect(":memory:"); db.execute("CREATE VIRTUAL TABLE t USING fts5(c)"); print("FTS5 OK")'
```

## 2. Clone & Install

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```

Or copy cleanly to `/opt/rebbeca` via the isolated installer (or `pip install .`):

```sh
python3 install.py /opt/rebbeca
```

## 3. Initialize an External `0700` Data Directory & Run Commands

```sh
DATA="$HOME/.local/share/rebbeca-data"
mkdir -p "$DATA" && chmod 0700 "$DATA"
python3 -m rebbeca --data-dir "$DATA" health
python3 -m rebbeca --data-dir "$DATA" register myapp
cp examples/sample_settings.json "$DATA/projects/myapp/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json myapp settings.json enabled
python3 -m rebbeca --data-dir "$DATA" submit myapp settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" analyze ./rebbeca
python3 -m rebbeca --data-dir "$DATA" extensions
```

## 4. Loopback Status Dashboard

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang en
```
