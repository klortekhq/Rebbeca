# Contributing to Rebbeca

Contributions improving reliability, security, optimization, and documentation are welcome.

1. Keep `rebbeca/` runtime modules compatible with **Python 3.11+ standard library only** (`dependencies = []`).
2. Keep every core workflow **offline and local-only (zero external billing)**.
3. Preserve all `0700`/`0600`, `O_NOFOLLOW`, token redaction, and capability narrowing invariants.
4. Cover changes with `unittest` tests under `tests/`.
5. Never commit credentials, local filesystem paths, emails, or private IP addresses.

```sh
git clone https://github.com/klortekhq/Rebbeca.git
cd Rebbeca
python3 -m compileall -q rebbeca install.py examples
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```
