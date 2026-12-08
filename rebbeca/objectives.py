"""Persistent objectives for the foreground, deterministic worker."""
import fcntl
import json
import os
import stat
import uuid

from .verification import verify_json


def init_queue(core):
    core.db.execute("""
        CREATE TABLE IF NOT EXISTS portable_objectives (
            id TEXT PRIMARY KEY, project TEXT NOT NULL, fixture TEXT NOT NULL,
            required_key TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending'
                CHECK (state IN ('pending', 'verified', 'failed')),
            result TEXT
        )
    """)


def submit(core, project, fixture, key):
    objective = uuid.uuid4().hex
    core.db.execute(
        "INSERT INTO portable_objectives (id, project, fixture, required_key) VALUES (?, ?, ?, ?)",
        (objective, project, fixture, key),
    )
    return {"id": objective, "project": project, "state": "pending"}


def list_recent(core):
    return [dict(row) for row in core.db.execute(
        "SELECT id, project, state FROM portable_objectives ORDER BY rowid DESC LIMIT 100"
    )]


def run_next(core, directory):
    path = directory / "objectives.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "rb+") as lock:
        info = os.fstat(lock.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
            raise ValueError("The objective lock is unsafe.")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"state": "busy"}
        row = core.db.execute(
            "SELECT * FROM portable_objectives WHERE state='pending' ORDER BY rowid LIMIT 1"
        ).fetchone()
        if row is None:
            return {"state": "idle"}
        # The operation only reads a fixture. A process interrupted before
        # committing its outcome releases the lock and can safely replay.
        try:
            result = verify_json(core, directory, row["project"], row["fixture"],
                                 row["required_key"], task_id=row["id"])
        except (ValueError, OSError):
            result = {"status": "failed", "reason": "verification_failed"}
        core.db.execute("UPDATE portable_objectives SET state=?, result=? WHERE id=?",
                        (result["status"], json.dumps(result, sort_keys=True), row["id"]))
        return {"id": row["id"], "project": row["project"], "state": result["status"],
                "result": result}
