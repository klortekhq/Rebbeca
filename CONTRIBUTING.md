# Contributing to KLØRTEK REBBECA

Contributions that improve reliability, security, test coverage, and developer experience are welcome.

## Development Principles

1. **Python 3.11+ Standard Library Only:** Runtime code under `rebbeca/` must not require third-party PyPI packages.
2. **Zero Cloud Telemetry / Zero Mandatory Billing:** All core behavior must work offline using local SQLite WAL + FTS5.
3. **Security First:** Preserve `0700` data-dir enforcement, `O_NOFOLLOW` descriptor checks, `Host` / token verification in `status_server.py`, and secret redaction in `cognitive_core.py`.
4. **Test Coverage:** Add or update `unittest` cases under `tests/` for every behavioral fix or feature.
5. **No Secrets or Environment Artifacts:** Never commit API keys, OAuth tokens, `.sqlite3*` files, local filesystem paths, or private IP addresses.

## Local Workflow

```sh
git clone https://github.com/klortekhq/rebbeca.git
cd rebbeca
python3 -m compileall -q rebbeca install.py examples
python3 -m unittest discover -s tests -v
python3 examples/quickstart.py
```

Submit pull requests targeting the `main` branch with a concise summary and test output.
