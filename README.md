# REBBECA

Portable development candidate for the self-hosted engineering platform. This checkout validates the existing SQLite cognitive core and a bounded local engineering check. See [Spanish](README.es.md).

## Run a first local check

Use Linux with Python 3.11 or newer and SQLite with FTS5. To copy the reviewed tree into a fresh application directory, run `python3 install.py /path/to/new/rebbeca` and change into that directory. The checkout can also run directly. Use a fresh data directory with mode 0700 outside the source tree.

```sh
DATA="$(mktemp -d)"
python3 -m rebbeca --data-dir "$DATA" health
python3 -m rebbeca --data-dir "$DATA" register example
printf '{"enabled":true}\n' > "$DATA/projects/example/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json example settings.json enabled
```

The check records evidence in the local database. No provider, network service or external account is required. Source provenance and redistribution review are pending. This candidate has no public release. Continuous scheduling, cloud provider adapters and the live operator interface are outside this build.

## Local queue and dashboard

Register a local objective, process the next entry with the deterministic provider, and export a read-only dashboard. Another process can resume the queue if the foreground worker is interrupted. Failed verifications remain in the queue history.
```sh
python3 -m rebbeca --data-dir "$DATA" submit example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" status-html > "$DATA/status.html"
```


## Local status API

To serve the read-only dashboard and `GET /api/v1/objectives`, create a random installation-specific token and start the foreground process. The service binds to loopback. Use `operator` as the username and the generated token as the password.

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status
```

## Support the Project

[![Support REBBECA on Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee is the official KLØRTEK channel for voluntary donations. Contributions support ongoing open-source development, new features, infrastructure and maintenance, research and innovation, security and stability improvements, documentation, and the project's long-term sustainability. REBBECA remains free and open source. Contributions are optional and have no effect on access to features.
