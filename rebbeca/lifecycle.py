"""Portable service management, universal protected workload policy & recoverable upgrades."""
from __future__ import annotations

from contextlib import closing

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time
from typing import Any

from .config import StorageLayout


PROTECTED_WORKLOAD_CATEGORIES = frozenset({
    "media_server",
    "database",
    "storage",
    "downloader",
    "webapp",
    "vm",
    "desktop",
    "game",
    "custom",
})


@dataclass(frozen=True)
class ProtectedWorkloadPolicy:
    """User-configurable protected services with zero mandatory KLØRTEK dependencies."""

    protected_names: tuple[str, ...] = ()
    categories: tuple[str, ...] = ("media_server", "database")
    min_free_ram_mib: int = 1024
    min_free_disk_gib: float = 8.0
    hysteresis_seconds: int = 60
    optional_mode: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        issues: list[str] = []
        unknown = set(self.categories) - PROTECTED_WORKLOAD_CATEGORIES
        if unknown:
            issues.append(f"UNKNOWN_PROTECTED_CATEGORIES:{sorted(unknown)}")
        if self.min_free_ram_mib < 128:
            issues.append("MIN_FREE_RAM_TOO_LOW")
        return issues


def evaluate_resource_admission(
    hw: dict[str, Any],
    policy: ProtectedWorkloadPolicy,
    *,
    active_workloads: list[str] | None = None,
) -> dict[str, Any]:
    """Compute portable system resource state (NORMAL/CONSTRAINED/WORKLOAD_PROTECTED/PRESSURE/CRITICAL)."""
    avail_mib = int(hw.get("mem_available_mib") or 0)
    disk_gib = float(hw.get("free_disk_gib") or 0.0)
    active = [w for w in (active_workloads or []) if w]

    if avail_mib < max(256, policy.min_free_ram_mib // 2):
        state = "CRITICAL"
        heavy_admitted = False
    elif disk_gib < policy.min_free_disk_gib:
        state = "STORAGE_PRESSURE"
        heavy_admitted = False
    elif avail_mib < policy.min_free_ram_mib:
        state = "MEMORY_PRESSURE"
        heavy_admitted = False
    elif any((not policy.protected_names) or (w in set(policy.protected_names)) for w in active):
        state = "WORKLOAD_PROTECTED"
        heavy_admitted = False
    elif avail_mib < policy.min_free_ram_mib * 2:
        state = "CONSTRAINED"
        heavy_admitted = True
    else:
        state = "NORMAL"
        heavy_admitted = True

    return {
        "state": state,
        "heavy_workloads_admitted": heavy_admitted,
        "lightweight_work_admitted": state != "CRITICAL",
        "active_protected_workloads": active,
        "mem_available_mib": avail_mib,
        "free_disk_gib": disk_gib,
    }


def detect_service_managers() -> dict[str, Any]:
    """Probe available platform service managers without assuming systemd or Docker."""
    plat = sys.platform
    return {
        "platform": plat,
        "systemd": bool(shutil.which("systemctl")),
        "unraid": Path("/etc/unraid-version").is_file(),
        "launchd": plat == "darwin" or bool(shutil.which("launchctl")),
        "windows_schtasks": os.name == "nt" or bool(shutil.which("schtasks")),
        "docker": bool(shutil.which("docker")),
        "podman": bool(shutil.which("podman")),
        "user_foreground": True,
    }


def generate_service_spec(target: str, layout: StorageLayout) -> dict[str, Any]:
    """Generate a portable, unprivileged service definition for the requested manager."""
    py = sys.executable or "python3"
    data = str(layout.data_dir)
    lang = layout.language

    if target in ("systemd_user", "systemd_system"):
        content = (
            "[Unit]\nDescription=Rebbeca Autonomous Platform\nAfter=network.target\n\n"
            "[Service]\nType=simple\n"
            f"ExecStart={py} -m rebbeca --data-dir \"{data}\" serve-status --lang {lang} --port 8765\n"
            "Restart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n"
        )
        return {"target": target, "filename": "rebbeca.service", "content": content}
    if target == "macos_launchd":
        content = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            "<plist version=\"1.0\"><dict><key>Label</key><string>io.klortekhq.rebbeca</string>"
            f"<key>ProgramArguments</key><array><string>{py}</string><string>-m</string><string>rebbeca</string>"
            f"<string>--data-dir</string><string>{data}</string><string>health</string></array>"
            "<key>RunAtLoad</key><true/></dict></plist>\n"
        )
        return {"target": target, "filename": "io.klortekhq.rebbeca.plist", "content": content}
    if target in ("windows_task_scheduler", "windows_service"):
        content = (
            f'schtasks /Create /TN "RebbecaService" /SC ONSTART '
            f'/TR "\"{py}\" -m rebbeca --data-dir \"{data}\" health" /F\n'
        )
        return {"target": target, "filename": "register-rebbeca-task.cmd", "content": content}
    if target in ("docker_compose", "podman_compose"):
        content = (
            "services:\n  rebbeca:\n    build: .\n    restart: unless-stopped\n"
            f"    volumes:\n      - {data}:/var/lib/rebbeca/data\n"
            '    ports:\n      - "127.0.0.1:8765:8765"\n'
        )
        return {"target": target, "filename": "docker-compose.yml", "content": content}
    if target == "unraid_boot":
        content = f'#!/bin/sh\n"{py}" -m rebbeca --data-dir "{data}" health >/dev/null 2>&1 &\n'
        return {"target": target, "filename": "rebbeca-start.sh", "content": content}
    return {
        "target": "user_foreground",
        "filename": "run-rebbeca.sh",
        "content": f'"{py}" -m rebbeca --data-dir "{data}" health\n',
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_upgrade_snapshot(layout: StorageLayout, version: str) -> dict[str, Any]:
    """Take an online SQLite + config snapshot before upgrading so rollback is always recoverable."""
    layout.ensure_directories()
    snap_id = f"upgrade-{version}-{int(time.time())}"
    snap_dir = layout.backups_dir / snap_id
    snap_dir.mkdir(parents=True, exist_ok=True)
    artifacts: dict[str, dict[str, Any]] = {}

    db_path = layout.data_dir / "state.sqlite3"
    if db_path.is_file():
        dst_db = snap_dir / "state.sqlite3"
        with (
            closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as src_conn,
            closing(sqlite3.connect(dst_db, timeout=5)) as dst_conn,
        ):
            src_conn.backup(dst_conn)
        artifacts["state.sqlite3"] = {"sha256": _sha256_file(dst_db), "bytes": dst_db.stat().st_size, "type": "sqlite"}

    if layout.config_file.is_file():
        dst_cfg = snap_dir / "settings.json"
        shutil.copy2(layout.config_file, dst_cfg)
        artifacts["settings.json"] = {"sha256": _sha256_file(dst_cfg), "bytes": dst_cfg.stat().st_size, "type": "json"}

    manifest = {
        "schema": 1,
        "snapshot_id": snap_id,
        "version": version,
        "created_at": int(time.time()),
        "artifacts": artifacts,
    }
    (snap_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"snapshot_dir": str(snap_dir), **manifest}


def verify_upgrade_snapshot(snapshot_dir: Path) -> dict[str, Any]:
    """Verify SHA-256 checksums and SQLite integrity on an upgrade snapshot."""
    mpath = snapshot_dir / "manifest.json"
    if not mpath.is_file():
        raise ValueError(f"Missing snapshot manifest: {mpath}")
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    results: dict[str, Any] = {}
    for fname, meta in (manifest.get("artifacts") or {}).items():
        fpath = snapshot_dir / fname
        if not fpath.is_file() or fpath.is_symlink():
            raise ValueError(f"Missing or unsafe artifact {fname}")
        actual = _sha256_file(fpath)
        if actual != meta.get("sha256"):
            raise ValueError(f"Checksum mismatch for {fname}")
        if meta.get("type") == "sqlite":
            with closing(sqlite3.connect(fpath.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as c:
                chk = c.execute("PRAGMA integrity_check").fetchone()[0]
                if chk != "ok":
                    raise ValueError(f"SQLite integrity check failed for {fname}: {chk}")
        results[fname] = {"sha256_match": True, "ok": True}
    return {"snapshot_dir": str(snapshot_dir), "verified": True, "artifacts": results}


def rollback_upgrade_snapshot(snapshot_dir: Path, layout: StorageLayout) -> dict[str, Any]:
    """Restore a verified snapshot with all users of the live database stopped."""
    ver = verify_upgrade_snapshot(snapshot_dir)
    restored: list[str] = []
    snap_db = snapshot_dir / "state.sqlite3"
    if snap_db.is_file():
        live_db = layout.data_dir / "state.sqlite3"
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = live_db.with_name(live_db.name + suffix)
            if sidecar.exists() or sidecar.is_symlink():
                raise ValueError("Stop Rebbeca and close or recover the live SQLite database before rollback.")
        tmp_db = layout.data_dir / f".state.restore.{os.getpid()}.sqlite3"
        try:
            with (
                closing(sqlite3.connect(snap_db.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as src,
                closing(sqlite3.connect(tmp_db, timeout=5)) as dst,
            ):
                src.backup(dst)
            os.replace(tmp_db, live_db)
        finally:
            tmp_db.unlink(missing_ok=True)
        restored.append("state.sqlite3")
    snap_cfg = snapshot_dir / "settings.json"
    if snap_cfg.is_file():
        tmp_cfg = layout.config_file.with_name(f".settings.restore.{os.getpid()}.json")
        shutil.copy2(snap_cfg, tmp_cfg)
        os.replace(tmp_cfg, layout.config_file)
        restored.append("settings.json")
    return {"rolled_back": True, "restored": restored, "verification": ver}
