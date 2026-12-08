"""Deterministic interval scheduler for Rebbeca ($0.00 local maintenance & checks)."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time
from typing import Any, Callable


class PortableScheduler:
    """SQLite-persisted recurring task scheduler without daemon contention."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with closing(sqlite3.connect(self.db_path, timeout=15.0)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS scheduled_jobs (
                    job_id TEXT PRIMARY KEY,
                    interval_seconds INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_run_at INTEGER NOT NULL DEFAULT 0,
                    last_status TEXT NOT NULL DEFAULT 'NEVER',
                    last_summary TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.commit()

    def register_job(self, job_id: str, *, interval_seconds: int, description: str, enabled: bool = True) -> None:
        with closing(sqlite3.connect(self.db_path, timeout=15.0)) as conn:
            conn.execute(
                """INSERT INTO scheduled_jobs(job_id, interval_seconds, description, enabled)
                   VALUES(?,?,?,?)
                   ON CONFLICT(job_id) DO UPDATE SET
                     interval_seconds=excluded.interval_seconds,
                     description=excluded.description,
                     enabled=excluded.enabled""",
                (job_id, max(1, int(interval_seconds)), description, int(bool(enabled))),
            )
            conn.commit()

    def list_jobs(self) -> list[dict[str, Any]]:
        with closing(sqlite3.connect(self.db_path, timeout=15.0)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute("SELECT * FROM scheduled_jobs ORDER BY job_id").fetchall()]

    def run_due(self, runners: dict[str, Callable[[], tuple[str, str]]], *, now_ts: int | None = None) -> list[dict[str, Any]]:
        now = int(now_ts if now_ts is not None else time.time())
        executed: list[dict[str, Any]] = []
        with closing(sqlite3.connect(self.db_path, timeout=15.0)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM scheduled_jobs WHERE enabled=1 ORDER BY job_id").fetchall()
            for r in rows:
                jid = r["job_id"]
                if jid not in runners:
                    continue
                if now - int(r["last_run_at"]) < int(r["interval_seconds"]):
                    continue
                status, summary = runners[jid]()
                conn.execute(
                    "UPDATE scheduled_jobs SET last_run_at=?, last_status=?, last_summary=? WHERE job_id=?",
                    (now, str(status), str(summary)[:320], jid),
                )
                executed.append({"job_id": jid, "status": status, "summary": summary, "cost_usd": 0.0})
            conn.commit()
        return executed
