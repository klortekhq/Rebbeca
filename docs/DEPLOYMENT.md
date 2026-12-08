# Self-Hosted Deployment Guide

This guide covers running KLØRTEK Rebbeca persistently on a Linux host or inside Docker with strict filesystem isolation.

---

## 1. Standard Linux Host Layout

Keep application code separate from mutable runtime data:

- **Application directory (read-only/isolated):** `/opt/rebbeca`
- **Data directory (`0700` owned by service user):** `/var/lib/rebbeca/data`
- **Operator token (`0600` owned by service user):** `/var/lib/rebbeca/data/operator.token`
- **Backups (`0700` directory, `0600` snapshots):** `/var/lib/rebbeca/backups`

### Create service user and install

```sh
sudo useradd --system --home /var/lib/rebbeca --shell /usr/sbin/nologin rebbeca
sudo mkdir -p /opt /var/lib/rebbeca/data /var/lib/rebbeca/backups
sudo python3 install.py /opt/rebbeca
sudo chown -R root:rebbeca /opt/rebbeca
sudo chmod 0750 /opt/rebbeca
sudo chown -R rebbeca:rebbeca /var/lib/rebbeca
sudo chmod 0700 /var/lib/rebbeca /var/lib/rebbeca/data /var/lib/rebbeca/backups
```

Generate the operator token as the `rebbeca` user:

```sh
sudo -u rebbeca sh -c 'umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > /var/lib/rebbeca/data/operator.token'
```

Verify database health:

```sh
sudo -u rebbeca python3 -m rebbeca --data-dir /var/lib/rebbeca/data health
```

---

## 2. `systemd` Unit for the Loopback Status Service

Create `/etc/systemd/system/rebbeca-status.service`:

```ini
[Unit]
Description=KLORTEK Rebbeca Loopback Status Server
After=network.target

[Service]
Type=simple
User=rebbeca
Group=rebbeca
WorkingDirectory=/opt/rebbeca
ExecStart=/usr/bin/python3 -m rebbeca --data-dir /var/lib/rebbeca/data serve-status --port 8765 --lang en
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/rebbeca/data

[Install]
WantedBy=multi-user.target
```

Enable and start:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now rebbeca-status.service
```

If you expose the UI remotely, place a TLS-terminating reverse proxy (Nginx / Caddy) in front of `127.0.0.1:8765` that preserves Basic Auth or adds mutual TLS/SSO and sets `Host: 127.0.0.1:8765`.

---

## 3. Docker Deployment

Build and run with a persistent volume mounted at `/var/lib/rebbeca/data`:

```sh
docker build -t rebbeca:0.2.0 .

docker volume create rebbeca_data
docker run --rm -v rebbeca_data:/var/lib/rebbeca/data rebbeca:0.2.0 health
```

To run the status API inside Docker on loopback (`127.0.0.1`):

```sh
docker run --rm -v rebbeca_data:/var/lib/rebbeca/data --entrypoint /bin/sh rebbeca:0.2.0   -c 'umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > /var/lib/rebbeca/data/operator.token'

docker run -d --name rebbeca-status --restart unless-stopped   -p 127.0.0.1:8765:8765   -v rebbeca_data:/var/lib/rebbeca/data   rebbeca:0.2.0 serve-status --port 8765 --lang es
```

---

## 4. Safe Backups & Upgrades

- **Backups:** never copy live `-wal`/`-shm` SQLite files blindly while writers run. Use `CognitiveCore.consistent_backup(dst_path)` (which invokes SQLite's online `backup()` API cleanly and locks mode `0600`).
- **Upgrades:** install the new version into `/opt/rebbeca.new` with `python3 install.py /opt/rebbeca.new`, stop `rebbeca-status`, swap directories atomically, and restart. `/var/lib/rebbeca/data` remains untouched across upgrades.
