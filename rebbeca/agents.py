"""Portable registry of specialized single-purpose agents and isolated chat threads."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

VALID_EFFORTS = frozenset({"auto", "low", "medium", "high", "xhigh"})
VALID_PROVIDERS: tuple[str, ...] = (
    "codex_cli",
    "gemini_cli",
    "gemini_free",
    "antigravity_cli",
    "local_fallback",
)
PROVIDER_CATALOG: tuple[dict[str, str], ...] = (
    {"id": "codex_cli", "label": "Codex CLI", "short_label": "Codex", "description": "Isolated Codex CLI execution."},
    {"id": "gemini_cli", "label": "Gemini CLI (OAuth)", "short_label": "Gemini CLI", "description": "Google OAuth session via Gemini CLI."},
    {"id": "gemini_free", "label": "Gemini API (Key)", "short_label": "Gemini API", "description": "Google Gemini REST API with configured key."},
    {"id": "antigravity_cli", "label": "Antigravity Broker", "short_label": "Antigravity", "description": "Local multi-model broker routing."},
    {"id": "local_fallback", "label": "Local Offline Fallback", "short_label": "Local", "description": "Deterministic local offline fallback."},
)

DEFAULT_AGENTS: tuple[dict[str, Any], ...] = (
    {
        "id": "general",
        "name": "Rebbeca (General)",
        "role": "General engineering coordinator across workspaces, objectives, and memory.",
        "icon": "RB",
        "system_prompt": (
            "You are Rebbeca, a senior autonomous engineering coordinator. "
            "Respond concisely with verified facts, clear next steps, and structured evidence."
        ),
        "default_workspace": "default",
        "effort_preference": "auto",
        "model_preference": "auto",
        "allowed_providers": ["all"],
        "auto_enqueue": 1,
        "is_builtin": 1,
    },
    {
        "id": "architect",
        "name": "Code Architect",
        "role": "Architecture design, clean refactors, concurrency review, and root-cause debugging.",
        "icon": "AR",
        "system_prompt": (
            "You are a dedicated code architect focused strictly on system design, minimal diffs, "
            "SQLite/concurrency safety, and testable abstractions."
        ),
        "default_workspace": "default",
        "effort_preference": "high",
        "model_preference": "auto",
        "allowed_providers": ["all"],
        "auto_enqueue": 1,
        "is_builtin": 0,
    },
    {
        "id": "researcher",
        "name": "Technical Researcher",
        "role": "Read-only trade-off analysis, comparisons, and risk discovery without queuing jobs.",
        "icon": "RS",
        "system_prompt": (
            "You are a dedicated research specialist who inspects existing files and facts before advising, "
            "separating verified observations from hypotheses without queuing background tasks."
        ),
        "default_workspace": "default",
        "effort_preference": "medium",
        "model_preference": "auto",
        "allowed_providers": ["all"],
        "auto_enqueue": 0,
        "is_builtin": 0,
    },
    {
        "id": "docs",
        "name": "Documentation Specialist",
        "role": "Technical writing, READMEs, API specifications, and structured changelogs.",
        "icon": "DC",
        "system_prompt": (
            "You are a technical documentation specialist writing concise, accurate Markdown grounded "
            "strictly in observed code and interfaces."
        ),
        "default_workspace": "default",
        "effort_preference": "medium",
        "model_preference": "auto",
        "allowed_providers": ["all"],
        "auto_enqueue": 0,
        "is_builtin": 0,
    },
)


def _slugify(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", str(raw or "").strip().lower()).strip("-_")[:40]


def normalize_allowed_providers(raw: Any) -> list[str]:
    """Normalize agent AI provider list into ["all"] or a deduplicated valid list."""
    if raw is None:
        return ["all"]
    if isinstance(raw, str):
        txt = raw.strip()
        if not txt:
            return ["all"]
        if txt.startswith("["):
            try:
                parsed = json.loads(txt)
                raw_seq = parsed if isinstance(parsed, list) else [txt]
            except ValueError:
                raw_seq = txt.split(",")
        else:
            raw_seq = txt.split(",")
    elif isinstance(raw, (list, tuple, set)):
        raw_seq = list(raw)
    else:
        raise ValueError("Invalid provider selection format.")
    items: list[str] = []
    for entry in raw_seq:
        pid = str(entry or "").strip().lower()
        if not pid:
            continue
        if pid in ("all", "auto", "*"):
            return ["all"]
        if pid not in VALID_PROVIDERS:
            raise ValueError(f"Invalid AI provider: {pid}")
        if pid not in items:
            items.append(pid)
    if not items or len(items) == len(VALID_PROVIDERS):
        return ["all"]
    return items


def resolve_provider_chain(agent: dict[str, Any] | None) -> tuple[str, ...] | None:
    """Return explicit provider chain tuple for routing, or None for automatic all-provider mode."""
    allowed = normalize_allowed_providers((agent or {}).get("allowed_providers"))
    if not allowed or allowed == ["all"]:
        return None
    return tuple(allowed)


class AgentStore:
    """SQLite WAL-backed store for specialized single-purpose agents and isolated threads."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.db_path = self.directory / "agents.sqlite3"
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agents (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    icon TEXT NOT NULL DEFAULT 'AG',
                    system_prompt TEXT NOT NULL,
                    default_workspace TEXT NOT NULL DEFAULT 'default',
                    effort_preference TEXT NOT NULL DEFAULT 'auto',
                    model_preference TEXT NOT NULL DEFAULT 'auto',
                    allowed_providers TEXT NOT NULL DEFAULT '["all"]',
                    auto_enqueue INTEGER NOT NULL DEFAULT 1,
                    is_builtin INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_messages (
                    id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    workspace TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ag_msg ON agent_messages(agent_id, created_at DESC);
                """
            )
            ag_cols = {r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()}
            if "model_preference" not in ag_cols:
                conn.execute("ALTER TABLE agents ADD COLUMN model_preference TEXT NOT NULL DEFAULT 'auto'")
            if "allowed_providers" not in ag_cols:
                conn.execute("""ALTER TABLE agents ADD COLUMN allowed_providers TEXT NOT NULL DEFAULT '["all"]'""")
            now = int(time.time())
            for ag in DEFAULT_AGENTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO agents
                    (id, name, role, icon, system_prompt, default_workspace,
                     effort_preference, model_preference, allowed_providers, auto_enqueue, is_builtin, created_at, updated_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        ag["id"], ag["name"], ag["role"], ag["icon"], ag["system_prompt"],
                        ag["default_workspace"], ag["effort_preference"], ag["model_preference"],
                        json.dumps(ag["allowed_providers"]), ag["auto_enqueue"],
                        ag["is_builtin"], now, now,
                    ),
                )
        finally:
            conn.close()
        if self.db_path.exists():
            os.chmod(self.db_path, 0o600)

    @staticmethod
    def _row_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            allowed = normalize_allowed_providers(d.get("allowed_providers"))
        except ValueError:
            allowed = ["all"]
        d["allowed_providers"] = allowed
        d["provider_mode"] = "all" if allowed == ["all"] else ("single" if len(allowed) == 1 else "custom")
        d["model_preference"] = str(d.get("model_preference") or "auto")
        d["auto_enqueue"] = bool(d.get("auto_enqueue", 1))
        d["is_builtin"] = bool(d.get("is_builtin", 0))
        d["message_count"] = int(d.get("message_count") or 0)
        return d

    def list_agents(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT a.*, COALESCE(m.cnt, 0) AS message_count
                FROM agents a
                LEFT JOIN (SELECT agent_id, COUNT(*) AS cnt FROM agent_messages GROUP BY agent_id) m
                  ON m.agent_id = a.id
                ORDER BY CASE WHEN a.id='general' THEN 0 ELSE 1 END, a.is_builtin DESC, a.updated_at DESC, a.name ASC
                """
            ).fetchall()
            return [self._row_dict(r) for r in rows]
        finally:
            conn.close()

    def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        aid = _slugify(agent_id) or "general"
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT a.*, (SELECT COUNT(*) FROM agent_messages WHERE agent_id=a.id) AS message_count
                FROM agents a WHERE a.id=?
                """,
                (aid,),
            ).fetchone()
            return self._row_dict(row) if row else None
        finally:
            conn.close()

    def create_agent(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Invalid agent payload.")
        name = str(body.get("name") or "").strip()
        if len(name) < 2 or len(name) > 64:
            raise ValueError("Agent name must be 2 to 64 characters.")
        role = str(body.get("role") or "").strip()[:160] or "Specialized assistant"
        system_prompt = str(body.get("system_prompt") or "").strip()
        if len(system_prompt) < 10 or len(system_prompt) > 4000:
            raise ValueError("Agent system prompt must be 10 to 4000 characters.")
        effort = str(body.get("effort_preference") or "auto").strip().lower()
        if effort not in VALID_EFFORTS:
            raise ValueError("Invalid effort preference.")
        model = str(body.get("model_preference") or "auto").strip()[:80] or "auto"
        allowed = normalize_allowed_providers(body.get("allowed_providers"))
        aid = _slugify(str(body.get("id") or "") or name)
        if not aid or aid == "general":
            aid = f"agent-{uuid.uuid4().hex[:6]}"
        icon = re.sub(r"[^a-zA-Z0-9]", "", str(body.get("icon") or "")).upper()[:2] or "AG"
        ws = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("default_workspace") or "default"))[:48] or "default"
        auto_enqueue = 1 if bool(body.get("auto_enqueue", True)) else 0
        now = int(time.time())
        conn = self._connect()
        try:
            if conn.execute("SELECT 1 FROM agents WHERE id=?", (aid,)).fetchone():
                aid = f"{aid[:32]}-{uuid.uuid4().hex[:4]}"
            conn.execute(
                """
                INSERT INTO agents
                (id, name, role, icon, system_prompt, default_workspace,
                 effort_preference, model_preference, allowed_providers, auto_enqueue, is_builtin, created_at, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,0,?,?)
                """,
                (aid, name, role, icon, system_prompt, ws, effort, model, json.dumps(allowed), auto_enqueue, now, now),
            )
        finally:
            conn.close()
        return self.get_agent(aid) or {}

    def update_agent(self, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise ValueError("Invalid agent payload.")
        aid = _slugify(agent_id)
        cur = self.get_agent(aid) if aid else None
        if not cur:
            raise ValueError("Agent not found.")
        name = str(body.get("name") if "name" in body and body["name"] is not None else cur["name"]).strip()
        if len(name) < 2 or len(name) > 64:
            raise ValueError("Agent name must be 2 to 64 characters.")
        role = str(body.get("role") if "role" in body and body["role"] is not None else cur["role"]).strip()[:160]
        prompt = str(body.get("system_prompt") if "system_prompt" in body and body["system_prompt"] is not None else cur["system_prompt"]).strip()
        if len(prompt) < 10 or len(prompt) > 4000:
            raise ValueError("Agent system prompt must be 10 to 4000 characters.")
        effort = str(body.get("effort_preference") or cur["effort_preference"]).strip().lower()
        if effort not in VALID_EFFORTS:
            raise ValueError("Invalid effort preference.")
        model = str(body.get("model_preference") or cur.get("model_preference") or "auto").strip()[:80] or "auto"
        raw_allowed = body["allowed_providers"] if "allowed_providers" in body else cur.get("allowed_providers", ["all"])
        allowed = normalize_allowed_providers(raw_allowed)
        icon = re.sub(r"[^a-zA-Z0-9]", "", str(body.get("icon") or cur["icon"])).upper()[:2] or cur["icon"]
        ws = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("default_workspace") or cur["default_workspace"]))[:48] or cur["default_workspace"]
        auto_enqueue = 1 if bool(body.get("auto_enqueue", cur["auto_enqueue"])) else 0
        now = int(time.time())
        conn = self._connect()
        try:
            conn.execute(
                """
                UPDATE agents
                SET name=?, role=?, icon=?, system_prompt=?, default_workspace=?,
                    effort_preference=?, model_preference=?, allowed_providers=?, auto_enqueue=?, updated_at=?
                WHERE id=?
                """,
                (name, role, icon, prompt, ws, effort, model, json.dumps(allowed), auto_enqueue, now, aid),
            )
        finally:
            conn.close()
        return self.get_agent(aid) or {}

    def delete_agent(self, agent_id: str) -> dict[str, Any]:
        aid = _slugify(agent_id)
        if not aid or aid == "general":
            raise ValueError("Cannot delete the primary general agent.")
        conn = self._connect()
        try:
            if not conn.execute("SELECT 1 FROM agents WHERE id=?", (aid,)).fetchone():
                raise ValueError("Agent not found.")
            removed = conn.execute("DELETE FROM agent_messages WHERE agent_id=?", (aid,)).rowcount
            conn.execute("DELETE FROM agents WHERE id=?", (aid,))
            return {"deleted": aid, "deleted_messages": int(removed or 0)}
        finally:
            conn.close()

    def clear_thread(self, agent_id: str) -> dict[str, Any]:
        aid = _slugify(agent_id) or "general"
        conn = self._connect()
        try:
            cnt = conn.execute("DELETE FROM agent_messages WHERE agent_id=?", (aid,)).rowcount
            return {"agent_id": aid, "cleared_messages": int(cnt or 0)}
        finally:
            conn.close()

    def list_messages(self, agent_id: str = "general", *, limit: int = 60) -> list[dict[str, Any]]:
        aid = _slugify(agent_id) or "general"
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT id, agent_id, workspace, role, content, created_at FROM agent_messages WHERE agent_id=? ORDER BY created_at DESC LIMIT ?",
                (aid, max(1, min(200, int(limit)))),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
        finally:
            conn.close()

    def post_message(self, agent_id: str, content: str, *, workspace: str = "") -> dict[str, Any]:
        ag = self.get_agent(agent_id)
        if not ag:
            raise ValueError("Agent not found.")
        text = str(content or "").strip()
        if not text or len(text) > 8000:
            raise ValueError("Message content must be 1 to 8000 characters.")
        ws = re.sub(r"[^a-zA-Z0-9_-]", "", str(workspace or ag["default_workspace"]))[:48] or ag["default_workspace"]
        now = int(time.time())
        msg_id = hashlib.sha256(f"{ag['id']}:{now}:{uuid.uuid4().hex}".encode()).hexdigest()[:16]
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO agent_messages (id, agent_id, workspace, role, content, created_at) VALUES (?,?,?,?,?,?)",
                (msg_id, ag["id"], ws, "user", text, now),
            )
        finally:
            conn.close()
        return {"id": msg_id, "agent_id": ag["id"], "workspace": ws, "role": "user", "content": text, "created_at": now}
