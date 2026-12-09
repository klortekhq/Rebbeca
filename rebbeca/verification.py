"""Bounded local verification provider."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import PurePosixPath
import re
import stat


def verify_json(core, directory, project, fixture, required_key, *, task_id=None):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", project):
        raise ValueError("Invalid project ID.")
    relative = PurePosixPath(fixture)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("Use a regular file inside the registered project.")
    if os.name == "posix" and hasattr(os, "O_DIRECTORY"):
        flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
        with ExitStack() as cleanup:
            fd = os.open(directory, flags)
            cleanup.callback(os.close, fd)
            for part in ("projects", project, *relative.parts[:-1]):
                fd = os.open(part, flags, dir_fd=fd)
                cleanup.callback(os.close, fd)
            fd = os.open(relative.name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), dir_fd=fd)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError("Use a regular file inside the registered project.")
                raw = stream.read(1024 * 1024 + 1)
    else:
        from pathlib import Path as _Path
        proj_root = (_Path(directory) / "projects" / project).resolve()
        candidate = (proj_root / _Path(*relative.parts)).resolve()
        if candidate.is_symlink() or not candidate.is_relative_to(proj_root) or not candidate.is_file():
            raise ValueError("Use a regular file inside the registered project.")
        raw = candidate.read_bytes()[: 1024 * 1024 + 1]
    if len(raw) > 1024 * 1024:
        raise ValueError("The JSON fixture exceeds 1 MiB.")
    digest = hashlib.sha256(raw).hexdigest()
    state = {
        "task_id": task_id or "verify-json:" + digest,
        "project_id": project,
        "state": "READY",
        "capability_required": "deterministic_check",
        "estimated_cost_usd": 0.0,
        "evidence_ids": [digest],
    }
    if task_id:
        proposal = {"decision_id": "local:" + task_id + ":" + digest,
                    "task_id": task_id, "action": "DELEGATE",
                    "capability_required": "deterministic_check",
                    "evidence_ids": [digest], "reason_codes": ["DETERMINISTIC_JSON_CHECK"]}
        decision = core.validate_decision_proposal(proposal, state)
        core.record_event("LOCAL_VERIFICATION_DECISION", project, decision,
                          task_id=task_id, event_id=proposal["decision_id"])
    else:
        decision = core.decide_deterministic(state)
    if decision.get("action") != "DELEGATE":
        raise ValueError("The verification was not admitted.")
    data = json.loads(raw)
    if not isinstance(data, dict) or required_key not in data:
        raise ValueError("The required JSON key is absent.")
    core.store_memory(memory_type="episodic", project_id=project,
                      content="Verified presence of a required key in a JSON object.",
                      source_uri="local:sha256:" + digest, evidence_status="VERIFIED",
                      artifact_hash=digest)
    return {"status": "verified", "project": project, "sha256": digest}
