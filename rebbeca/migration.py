"""Offline provenance-preserving JSON/Base64-to-SQLite migrator (integrated from paperclip-legacy)."""
from __future__ import annotations

import base64
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key: {k}")
        out[k] = v
    return out


def migrate_records_json_to_sqlite(export_json: Path, dst_sqlite: Path) -> dict[str, Any]:
    """Migrate structured Base64 records from a JSON export into SQLite keeping verbatim SHA-256 digests."""
    raw = Path(export_json).read_bytes()
    payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    records = payload.get("registros") or payload.get("records") or []
    if not isinstance(records, list):
        raise ValueError("Export records must be a list.")

    dst = Path(dst_sqlite)
    dst.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with closing(sqlite3.connect(dst, timeout=15.0)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS migrated_records (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                provenance_json TEXT NOT NULL,
                payload_blob BLOB NOT NULL,
                payload_sha256 TEXT NOT NULL
            )
        """)
        migrated = 0
        for rec in records:
            rid = str(rec["id"])
            cat = str(rec.get("categoria") or rec.get("category") or "general")
            prov = json.dumps(rec.get("procedencia") or rec.get("provenance") or {}, sort_keys=True, ensure_ascii=False)
            b64 = rec.get("contenido_b64") or rec.get("content_b64") or ""
            blob = base64.b64decode(b64.encode("ascii"), validate=True) if b64 else str(rec.get("content") or "").encode("utf-8")
            sha = hashlib.sha256(blob).hexdigest()
            conn.execute(
                "INSERT OR REPLACE INTO migrated_records(id, category, provenance_json, payload_blob, payload_sha256) VALUES(?,?,?,?,?)",
                (rid, cat, prov, blob, sha),
            )
            migrated += 1
        conn.commit()
    return {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "records_migrated": migrated,
        "sqlite_path": str(dst),
        "cost_usd": 0.0,
    }
