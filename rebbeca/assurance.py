"""Integrity & verification observation recorder (integrated from KLORTEK platform-assurance)."""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import tempfile
from typing import Any


class AssuranceEngine:
    """Records immutable SHA-256 verification observations safely with atomic JSON replacement."""

    def __init__(self, storage_path: Path | str):
        self.storage_path = Path(storage_path)
        self._ensure_storage()

    def _ensure_storage(self) -> None:
        self.storage_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if not self.storage_path.is_file():
            self._write_all([])

    def _write_all(self, records: list[dict[str, Any]]) -> None:
        fd, tmp = tempfile.mkstemp(prefix=".assurance-", dir=self.storage_path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                if hasattr(os, 'fchmod'): os.fchmod(fh.fileno(), 0o600)
                fh.write(json.dumps(records, indent=2, ensure_ascii=False) + chr(10))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.storage_path)
        except Exception:
            Path(tmp).unlink(missing_ok=True)
            raise

    def list_observations(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.storage_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def record_observation(
        self,
        target_id: str,
        source_url: str,
        advisory_notes: str,
        fixture_sha256: str,
    ) -> dict[str, Any]:
        records = self.list_observations()
        entry = {
            "target_id": str(target_id),
            "source_url": str(source_url),
            "advisory_notes": str(advisory_notes),
            "fixture_sha256": str(fixture_sha256),
            "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": "VERIFIED_OBSERVATION",
        }
        records.append(entry)
        self._write_all(records)
        return entry
