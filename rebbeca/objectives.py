"""Persistent objectives for the foreground, deterministic worker."""
try:
    import fcntl  # type: ignore
except ImportError:
    fcntl = None  # type: ignore
try:
    import msvcrt  # type: ignore
except ImportError:
    msvcrt = None  # type: ignore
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


def _acquire_nonblocking_lock(lock_file) -> bool:
    if fcntl is not None:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
    if msvcrt is not None:
        try:
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    return True


def _release_lock(lock_file) -> None:
    if msvcrt is not None:
        try:
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass


def run_next(core, directory):
    path = directory / "objectives.lock"
    if path.is_symlink():
        raise ValueError("The objective lock must not be a symlink.")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "rb+") as lock:
        info = os.fstat(lock.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("The objective lock is unsafe.")
        if os.name == "posix" and (info.st_nlink != 1 or (hasattr(os, "getuid") and info.st_uid != os.getuid())):
            raise ValueError("The objective lock is unsafe.")
        if not _acquire_nonblocking_lock(lock):
            return {"state": "busy"}
        try:
            row = core.db.execute(
                "SELECT * FROM portable_objectives WHERE state='pending' ORDER BY rowid LIMIT 1"
            ).fetchone()
            if row is None:
                return {"state": "idle"}
            try:
                result = verify_json(core, directory, row["project"], row["fixture"],
                                     row["required_key"], task_id=row["id"])
            except (ValueError, OSError):
                result = {"status": "failed", "reason": "verification_failed"}
            core.db.execute("UPDATE portable_objectives SET state=?, result=? WHERE id=?",
                            (result["status"], json.dumps(result, sort_keys=True), row["id"]))
            return {"id": row["id"], "project": row["project"], "state": result["status"],
                    "result": result}
        finally:
            _release_lock(lock)
