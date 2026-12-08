# Getting Started with KLØRTEK REBBECA

This guide takes you from zero to a verified, working REBBECA instance in under two minutes.

---

## 1. Check Prerequisites

REBBECA requires only Python `3.11+` and SQLite compiled with `FTS5` (enabled in standard Linux Python builds):

```sh
python3 --version
python3 -c 'import sqlite3; db=sqlite3.connect(":memory:"); db.execute("CREATE VIRTUAL TABLE t USING fts5(c)"); print("FTS5 OK")'
```

---

## 2. Choose How to Install

### A. Clone and run directly

```sh
git clone https://github.com/klortekhq/rebbeca.git
cd rebbeca
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```

### B. Copy to an isolated runtime directory (`install.py`)

```sh
python3 install.py /opt/rebbeca
cd /opt/rebbeca
python3 -m rebbeca --help
```

`install.py` verifies Python `>= 3.11`, validates `FTS5`, copies the verified module tree atomically, and checks that no symbolic links are used.

### C. Install via `pip`

```sh
pip install .
rebbeca --help
```

---

## 3. Create an External `0700` Data Directory

REBBECA **forbids** placing runtime state inside the source repository and requires mode `0700` owned by your user:

```sh
DATA="$HOME/.local/share/rebbeca-data"   # Example; any folder outside the repo works
mkdir -p "$DATA"
chmod 0700 "$DATA"
```

Verify initialization:

```sh
python3 -m rebbeca --data-dir "$DATA" health
# {"mode": "local", "status": "ok"}
```

---

## 4. Register a Project and Verify a Fixture

```sh
python3 -m rebbeca --data-dir "$DATA" register myapp
cp examples/sample_settings.json "$DATA/projects/myapp/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json myapp settings.json enabled
```

Expected JSON output confirms `"status": "verified"` and records an immutable SHA-256 audit event in `state.sqlite3`.

---

## 5. Use the Durable Objective Queue

```sh
# 1. Queue a verification objective
python3 -m rebbeca --data-dir "$DATA" submit myapp settings.json enabled

# 2. Execute the next pending objective under non-blocking flock locking
python3 -m rebbeca --data-dir "$DATA" run-next

# 3. Inspect recent queue items
python3 -m rebbeca --data-dir "$DATA" objectives

# 4. Generate a standalone HTML report
python3 -m rebbeca --data-dir "$DATA" status-html --lang en > "$DATA/status.html"
```

---

## 6. Start the Authenticated Local Status Server

Create a dedicated operator token (`0600`, URL-safe random string between 32 and 128 characters):

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status --port 8765 --lang en
```

Query the JSON API or HTML dashboard from another shell:

```sh
curl -sS -u "operator:$(cat "$DATA/operator.token")" http://127.0.0.1:8765/api/v1/objectives
```

---

## Next Steps

- Explore [CLI, HTTP API & Python SDK](CLI_AND_API.md) to embed `CognitiveCore` directly in Python.
- Follow [Self-Hosted Deployment](DEPLOYMENT.md) to run REBBECA with `systemd` or Docker.
