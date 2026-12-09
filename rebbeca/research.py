"""Research source catalog & read-only quarantine (integrated from KLORTEK research)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from typing import Any


class ResearchCatalog:
    """Atomic JSON catalog tracking external technical references, licenses, and SHA-256 provenance."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)

    def load(self) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        try:
            data = json.loads(self.db_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, sources: list[dict[str, Any]]) -> None:
        fd, tmp = tempfile.mkstemp(prefix=".rescat-", dir=self.db_path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                if hasattr(os, 'fchmod'): os.fchmod(fh.fileno(), 0o600)
                fh.write(json.dumps(sources, indent=2, ensure_ascii=False) + chr(10))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.db_path)
        except Exception:
            Path(tmp).unlink(missing_ok=True)
            raise

    def catalog_source(
        self,
        name: str,
        source_type: str,
        license_type: str,
        purpose: str,
        *,
        commit: str = "HEAD",
        attribution: str = "KLORTEK HQ",
        file_path: Path | str | None = None,
    ) -> dict[str, Any]:
        content_hash = "none"
        if file_path is not None:
            fp = Path(file_path)
            if fp.is_file() and not fp.is_symlink():
                h = hashlib.sha256()
                with fp.open("rb") as fh:
                    for ch in iter(lambda: fh.read(65536), b""):
                        h.update(ch)
                content_hash = h.hexdigest()
        sources = self.load()
        entry = {
            "name": str(name),
            "source_type": str(source_type),
            "commit": str(commit),
            "license_type": str(license_type),
            "attribution": str(attribution),
            "purpose": str(purpose),
            "sha256": content_hash,
            "cataloged_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        sources.append(entry)
        self._save(sources)
        return entry


class ResearchQuarantine:
    """Places external reference archives into a path-safe 0444 read-only quarantine folder."""

    def __init__(self, quarantine_dir: Path | str):
        self.quarantine_dir = Path(quarantine_dir)
        self.quarantine_dir.mkdir(parents=True, mode=0o700, exist_ok=True)

    def isolate_file(self, source_path: Path | str, archive_name: str) -> dict[str, Any]:
        rel = PurePosixPath(archive_name)
        if rel.is_absolute() or len(rel.parts) != 1 or ".." in rel.parts:
            raise ValueError("archive_name must be a safe single filename.")
        src = Path(source_path)
        if not src.is_file() or src.is_symlink():
            return {"status": "error", "message": "Source file unavailable or symlink."}
        dst = (self.quarantine_dir.resolve() / rel.name)
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o444)
        return {
            "status": "isolated",
            "archive": rel.name,
            "path": str(dst),
            "safe_for_blind_import": False,
        }
