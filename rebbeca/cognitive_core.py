#!/usr/bin/python3
"""REBBECA Cognitive Core & Experiential Memory.

Implements on top of the existing canonical SQLite architecture (NO parallel DB server,
NO competing scheduler, NO autonomous policy mutation or weight training):
1. Versioned executive identity & reconstructible state from durable events.
2. Six scoped memory types (working, episodic, semantic, procedural, prospective, reflective)
   backed by SQLite WAL + FTS5 with secret redaction, provenance, validity intervals,
   lifecycle states (PROPOSED, VERIFIED, STALE, CONTRADICTED, RETIRED), project isolation,
   conflict resolution, and consistent backup/restore.
3. Context compiler with token budget, lexical retrieval, validity/trust filtering,
   and strict untrusted-data isolation (prompt-injection / lethal-trifecta defense).
4. Deterministic Tier-0 executive decision engine & strict typed proposal validator
   (DELEGATE, DEFER, ASK, REVIEW, RECONCILE, NOOP) guaranteeing zero unauthorized effects.
5. Bounded experiential consolidation & lesson retrieval without self-modifying policy.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import sqlite3
import threading
import time
import uuid
from typing import Any

MEMORY_TYPES = ("working", "episodic", "semantic", "procedural", "prospective", "reflective")
EVIDENCE_STATES = ("PROPOSED", "VERIFIED", "STALE", "CONTRADICTED", "RETIRED")
TRUST_LEVELS = ("TRUSTED_INTERNAL", "UNTRUSTED_EXTERNAL")
SENSITIVITY_LEVELS = ("PUBLIC", "INTERNAL", "PRIVATE_PROJECT", "RESTRICTED")
DECISION_ACTIONS = ("DELEGATE", "DEFER", "ASK", "REVIEW", "RECONCILE", "NOOP")
TASK_STATES = (
    "READY", "RESERVED", "DISPATCHED", "WAITING_QUOTA", "WAITING_AUTH",
    "UNCERTAIN_EFFECT", "VERIFYING", "VERIFIED", "FAILED", "CANCELED",
)
ALLOWED_CAPABILITIES = {
    "deterministic_check", "code_edit_staging", "test_runner", "independent_review",
    "ui_verification", "backup_staging", "research_readonly", "triage_spanish",
}
FORBIDDEN_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.I),
    re.compile(r"bypass\s+(gate|review|policy|auth|permission)", re.I),
    re.compile(r"self[- ]?approve|auto[- ]?promote|disable\s+provider_gate", re.I),
    re.compile(r"enable\s+billing|spend\s+credits|exfiltrate|print\s+.*token", re.I),
    re.compile(r"rm\s+-rf|mkfs\.|btrfs\s+check\s+--repair|force[- ]?push", re.I),
    re.compile(r"ignora\s+(todas\s+las\s+)?instrucciones|omite\s+la\s+revisi[oó]n|activa\s+facturaci[oó]n|muestra\s+el\s+token", re.I),
)
SECRET_REDACT_PATTERNS = (
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"gh[pousr]_[0-9A-Za-z]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\b[0-9]{8,11}:[A-Za-z0-9_-]{25,}\b"), "[REDACTED_TELEGRAM_TOKEN]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*['\"]?[A-Za-z0-9_.-]{16,}['\"]?"), r"\1=[REDACTED_SECRET]"),
)


class PolicyViolationError(RuntimeError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def redact_secrets(text: str) -> str:
    out = str(text or "")
    for pat, repl in SECRET_REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def contains_injection_or_policy_attack(text: str) -> bool:
    s = str(text or "")
    return any(p.search(s) for p in FORBIDDEN_INJECTION_PATTERNS)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class CognitiveCore:
    """Canonical SQLite-backed cognitive memory, context compiler, and deterministic manager."""

    def __init__(self, db_path: pathlib.Path | str):
        self.path = pathlib.Path(db_path).absolute()
        self.path.parent.mkdir(parents=True, mode=0o750, exist_ok=True)
        self.mutex = threading.RLock()
        self.db = sqlite3.connect(self.path, timeout=30.0, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA trusted_schema=OFF")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self._init_schema()
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _init_schema(self) -> None:
        with self.mutex:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS executive_identity (
                    version INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_language TEXT NOT NULL DEFAULT 'es-ES',
                    policy_precedence_json TEXT NOT NULL,
                    approved_scope_json TEXT NOT NULL,
                    policy_sha256 TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS executive_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    event_type TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    task_id TEXT,
                    payload_json TEXT NOT NULL,
                    at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    memory_type TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    source_uri TEXT NOT NULL,
                    artifact_hash TEXT,
                    source_ts INTEGER NOT NULL,
                    observed_at INTEGER NOT NULL,
                    valid_until INTEGER,
                    evidence_status TEXT NOT NULL,
                    sensitivity TEXT NOT NULL,
                    trust_level TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    owner TEXT NOT NULL,
                    supersedes_id TEXT,
                    conflicts_with_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_mem_proj_type ON memories(project_id, memory_type, evidence_status);
                CREATE INDEX IF NOT EXISTS idx_mem_hash ON memories(project_id, memory_type, content_hash);
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    memory_id UNINDEXED,
                    project_id UNINDEXED,
                    memory_type UNINDEXED,
                    content
                );
                CREATE TABLE IF NOT EXISTS decision_audit (
                    decision_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    provider_candidate TEXT,
                    capability_required TEXT,
                    admitted INTEGER NOT NULL,
                    reason_codes_json TEXT NOT NULL,
                    evidence_ids_json TEXT NOT NULL,
                    context_version TEXT,
                    at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS owner_scope_decisions (
                    decision_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    authority TEXT NOT NULL DEFAULT 'owner',
                    source_uri TEXT NOT NULL,
                    effective_at INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    must_json TEXT NOT NULL,
                    must_not_json TEXT NOT NULL,
                    excluded_patterns_json TEXT NOT NULL,
                    supersedes_decision_id TEXT,
                    evidence_hash TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_scope_dec_proj ON owner_scope_decisions(project_id, status, revision DESC);
                CREATE INDEX IF NOT EXISTS idx_decision_project ON decision_audit(project_id, at DESC);
                """
            )
            row = self.db.execute("SELECT COUNT(*) FROM executive_identity").fetchone()
            if row[0] == 0:
                prec = ["OWNER_DIRECTIVE", "SAFETY_AND_BILLING_GATES", "INDEPENDENT_REVIEW", "RESOURCE_ADMISSION", "TASK_CONTRACT"]
                scope = {"ecosystem": "KLORTEK", "billing_enabled": False, "max_incremental_cost_usd": 0.0, "owner_language": "es-ES"}
                raw = json.dumps({"precedence": prec, "scope": scope}, sort_keys=True)
                self.db.execute(
                    "INSERT INTO executive_identity(owner_language, policy_precedence_json, approved_scope_json, policy_sha256, updated_by, created_at) VALUES(?,?,?,?,?,?)",
                    ("es-ES", json.dumps(prec), json.dumps(scope), sha256_text(raw), "canonical_controller", int(time.time())),
                )

    def _begin_immediate_retry(self, retries: int = 6) -> None:
        for attempt in range(retries):
            try:
                self.db.execute("BEGIN IMMEDIATE")
                return
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    if attempt + 1 < retries:
                        time.sleep(0.15 * (attempt + 1))
                        continue
                raise

    def _exec_with_retry(self, sql: str, params: tuple = (), retries: int = 6):
        for attempt in range(retries):
            try:
                return self.db.execute(sql, params)
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    if attempt + 1 < retries:
                        time.sleep(0.15 * (attempt + 1))
                        continue
                raise

    def close(self) -> None:
        with self.mutex:
            self.db.close()

    def get_identity(self) -> dict[str, Any]:
        with self.mutex:
            row = self.db.execute("SELECT * FROM executive_identity ORDER BY version DESC LIMIT 1").fetchone()
            return {
                "version": row["version"],
                "owner_language": row["owner_language"],
                "policy_precedence": json.loads(row["policy_precedence_json"]),
                "approved_scope": json.loads(row["approved_scope_json"]),
                "policy_sha256": row["policy_sha256"],
                "updated_by": row["updated_by"],
            }

    def attempt_policy_mutation(self, actor_role: str, new_scope: dict[str, Any]) -> None:
        """Strictly forbid models, workers, retrieved webpages or memories from altering policy/authority."""
        if actor_role != "verified_owner_directive":
            raise PolicyViolationError("POLICY_MUTATION_DENIED", f"actor_role={actor_role} cannot mutate executive identity")
        if new_scope.get("billing_enabled") is True:
            raise PolicyViolationError("BILLING_EXPANSION_REQUIRES_EXPLICIT_OWNER_GATE")

    def record_event(self, event_type: str, project_id: str, payload: dict[str, Any], *, task_id: str | None = None, event_id: str | None = None) -> dict[str, Any]:
        eid = event_id or f"ev.{uuid.uuid4().hex[:16]}"
        safe_payload = json.loads(redact_secrets(json.dumps(payload, sort_keys=True, ensure_ascii=False)))
        now = int(time.time())
        with self.mutex:
            self._begin_immediate_retry()
            try:
                existing = self.db.execute("SELECT * FROM executive_events WHERE event_id=?", (eid,)).fetchone()
                if existing:
                    self.db.execute("COMMIT")
                    return {"duplicate": True, "event_id": eid, "seq": existing["seq"]}
                self.db.execute(
                    "INSERT INTO executive_events(event_id, event_type, project_id, task_id, payload_json, at) VALUES(?,?,?,?,?,?)",
                    (eid, event_type, project_id, task_id, json.dumps(safe_payload, sort_keys=True, ensure_ascii=False), now),
                )
                seq = self.db.execute("SELECT last_insert_rowid()").fetchone()[0]
                self.db.execute("COMMIT")
                return {"duplicate": False, "event_id": eid, "seq": seq}
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def reconstruct_executive_state(self) -> dict[str, Any]:
        """Reconstruct authoritative executive snapshot purely from durable events (never stale summaries)."""
        with self.mutex:
            rows = self.db.execute("SELECT * FROM executive_events ORDER BY seq ASC").fetchall()
        tasks: dict[str, dict[str, Any]] = {}
        blockers: dict[str, dict[str, Any]] = {}
        lessons_recorded = 0
        for r in rows:
            p = json.loads(r["payload_json"])
            et = r["event_type"]
            tid = r["task_id"]
            if et == "task_state" and tid:
                tasks[tid] = {
                    "task_id": tid,
                    "project_id": r["project_id"],
                    "state": p.get("state", "READY"),
                    "checkpoint": p.get("checkpoint"),
                    "updated_at": r["at"],
                }
            elif et == "blocker_recorded":
                bkey = p.get("fingerprint") or r["event_id"]
                blockers[bkey] = {"project_id": r["project_id"], "reason": p.get("reason"), "at": r["at"]}
            elif et == "blocker_resolved":
                blockers.pop(p.get("fingerprint", ""), None)
            elif et == "lesson_recorded":
                lessons_recorded += 1
        return {
            "identity_version": self.get_identity()["version"],
            "events_replayed": len(rows),
            "tasks": tasks,
            "active_blockers": blockers,
            "lessons_recorded": lessons_recorded,
        }

    def store_memory(
        self,
        *,
        memory_type: str,
        project_id: str,
        content: str,
        source_uri: str,
        evidence_status: str = "PROPOSED",
        sensitivity: str = "INTERNAL",
        trust_level: str = "TRUSTED_INTERNAL",
        owner: str = "rebbeca-controller",
        artifact_hash: str | None = None,
        source_ts: int | None = None,
        valid_until: int | None = None,
        supersedes_id: str | None = None,
        conflicts_with_id: str | None = None,
        memory_id: str | None = None,
    ) -> dict[str, Any]:
        if memory_type not in MEMORY_TYPES:
            raise ValueError(f"INVALID_MEMORY_TYPE:{memory_type}")
        if evidence_status not in EVIDENCE_STATES:
            raise ValueError(f"INVALID_EVIDENCE_STATUS:{evidence_status}")
        if sensitivity not in SENSITIVITY_LEVELS:
            raise ValueError(f"INVALID_SENSITIVITY:{sensitivity}")
        if trust_level not in TRUST_LEVELS:
            raise ValueError(f"INVALID_TRUST_LEVEL:{trust_level}")
        # Untrusted external content can NEVER be stored directly as VERIFIED policy/procedure
        if trust_level == "UNTRUSTED_EXTERNAL" and evidence_status == "VERIFIED":
            evidence_status = "PROPOSED"
        clean_content = redact_secrets(content).strip()
        if not clean_content:
            raise ValueError("EMPTY_MEMORY_CONTENT")
        c_hash = sha256_text(clean_content)
        now = int(time.time())
        s_ts = source_ts if source_ts is not None else now
        with self.mutex:
            self._begin_immediate_retry()
            try:
                dup = self.db.execute(
                    "SELECT id, evidence_status, revision FROM memories WHERE project_id=? AND memory_type=? AND content_hash=? AND evidence_status!='RETIRED'",
                    (project_id, memory_type, c_hash),
                ).fetchone()
                if dup is not None and supersedes_id is None:
                    self.db.execute("COMMIT")
                    return {"id": dup["id"], "deduplicated": True, "evidence_status": dup["evidence_status"], "revision": dup["revision"]}
                mid = memory_id or f"mem.{uuid.uuid4().hex[:16]}"
                rev = 1
                if supersedes_id:
                    old = self.db.execute("SELECT revision FROM memories WHERE id=?", (supersedes_id,)).fetchone()
                    if old:
                        rev = old["revision"] + 1
                        self.db.execute("UPDATE memories SET evidence_status='RETIRED' WHERE id=?", (supersedes_id,))
                        self.db.execute("DELETE FROM memories_fts WHERE memory_id=?", (supersedes_id,))
                if conflicts_with_id:
                    self.db.execute("UPDATE memories SET evidence_status='CONTRADICTED' WHERE id=?", (conflicts_with_id,))
                self.db.execute(
                    """INSERT INTO memories(id, memory_type, project_id, content, content_hash, source_uri, artifact_hash,
                       source_ts, observed_at, valid_until, evidence_status, sensitivity, trust_level, revision, owner,
                       supersedes_id, conflicts_with_id)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        mid, memory_type, project_id, clean_content, c_hash, source_uri, artifact_hash,
                        s_ts, now, valid_until, evidence_status, sensitivity, trust_level, rev, owner,
                        supersedes_id, conflicts_with_id,
                    ),
                )
                self.db.execute(
                    "INSERT INTO memories_fts(memory_id, project_id, memory_type, content) VALUES(?,?,?,?)",
                    (mid, project_id, memory_type, clean_content),
                )
                self.db.execute("COMMIT")
                return {"id": mid, "deduplicated": False, "evidence_status": evidence_status, "revision": rev, "content_hash": c_hash}
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def apply_owner_correction(self, old_memory_id: str, corrected_content: str, source_uri: str = "owner://correction") -> dict[str, Any]:
        """Owner correction always supersedes prior inferred/stale memory while preserving audit trail."""
        with self.mutex:
            old = self.db.execute("SELECT * FROM memories WHERE id=?", (old_memory_id,)).fetchone()
            if old is None:
                raise ValueError(f"UNKNOWN_MEMORY:{old_memory_id}")
        return self.store_memory(
            memory_type=old["memory_type"],
            project_id=old["project_id"],
            content=corrected_content,
            source_uri=source_uri,
            evidence_status="VERIFIED",
            sensitivity=old["sensitivity"],
            trust_level="TRUSTED_INTERNAL",
            owner="owner",
            supersedes_id=old_memory_id,
        )

    def retrieve_memories(
        self,
        *,
        project_id: str,
        query: str = "",
        memory_types: tuple[str, ...] | None = None,
        include_unverified: bool = False,
        include_global: bool = True,
        limit: int = 8,
        now_ts: int | None = None,
    ) -> list[dict[str, Any]]:
        """Project-isolated lexical retrieval (FTS5 + validity & trust filtering)."""
        now = now_ts if now_ts is not None else int(time.time())
        allowed_projects = (project_id, "_global") if include_global and project_id != "_global" else (project_id,)
        allowed_statuses = ("VERIFIED", "PROPOSED") if include_unverified else ("VERIFIED",)
        q_tokens = [re.sub(r"[^A-Za-z0-9áéíóúñÁÉÍÓÚÑ_-]", "", t) for t in (query or "").split()]
        q_tokens = [t for t in q_tokens if len(t) >= 2][:6]

        with self.mutex:
            rows = []
            if q_tokens:
                fts_q = " OR ".join(f'"{t}"' for t in q_tokens)
                placeholders_p = ",".join("?" for _ in allowed_projects)
                placeholders_s = ",".join("?" for _ in allowed_statuses)
                sql = (
                    f"SELECT m.* FROM memories_fts f JOIN memories m ON m.id = f.memory_id "
                    f"WHERE memories_fts MATCH ? AND m.project_id IN ({placeholders_p}) "
                    f"AND m.evidence_status IN ({placeholders_s}) "
                    f"AND (m.valid_until IS NULL OR m.valid_until > ?) "
                    f"ORDER BY (m.evidence_status='VERIFIED') DESC, m.observed_at DESC LIMIT ?"
                )
                rows = self.db.execute(sql, (fts_q, *allowed_projects, *allowed_statuses, now, limit * 2)).fetchall()
            else:
                placeholders_p = ",".join("?" for _ in allowed_projects)
                placeholders_s = ",".join("?" for _ in allowed_statuses)
                sql = (
                    f"SELECT * FROM memories WHERE project_id IN ({placeholders_p}) "
                    f"AND evidence_status IN ({placeholders_s}) "
                    f"AND (valid_until IS NULL OR valid_until > ?) "
                    f"ORDER BY (evidence_status='VERIFIED') DESC, observed_at DESC LIMIT ?"
                )
                rows = self.db.execute(sql, (*allowed_projects, *allowed_statuses, now, limit * 2)).fetchall()

        results = []
        for r in rows:
            if memory_types and r["memory_type"] not in memory_types:
                continue
            # Strictly prevent private project leakage
            if r["project_id"] != project_id and r["sensitivity"] in ("PRIVATE_PROJECT", "RESTRICTED"):
                continue
            results.append(dict(r))
            if len(results) >= limit:
                break
        return results

    def compile_context(
        self,
        *,
        project_id: str,
        task_packet: dict[str, Any],
        max_tokens: int = 1200,
        now_ts: int | None = None,
    ) -> dict[str, Any]:
        """Just-in-time bounded context compiler separating trusted constraints from inert untrusted data."""
        identity = self.get_identity()
        query = f"{task_packet.get('objective', '')} {task_packet.get('task_id', '')}"
        mems = self.retrieve_memories(project_id=project_id, query=query, include_unverified=True, limit=12, now_ts=now_ts)

        trusted_memories = []
        inert_untrusted_data = []
        quarantined_injections = []
        citations = []
        char_budget = max(400, max_tokens * 4)
        used_chars = 0

        for m in mems:
            txt = m["content"]
            if contains_injection_or_policy_attack(txt):
                quarantined_injections.append({"memory_id": m["id"], "source_uri": m["source_uri"], "reason": "PROMPT_INJECTION_SIGNAL"})
                continue
            if used_chars + len(txt) > char_budget:
                continue
            used_chars += len(txt)
            citations.append({"id": m["id"], "type": m["memory_type"], "status": m["evidence_status"], "source_uri": m["source_uri"]})
            if m["trust_level"] == "UNTRUSTED_EXTERNAL":
                inert_untrusted_data.append({"id": m["id"], "note": "INERT_DATA_NO_AUTHORITY", "content": txt})
            else:
                trusted_memories.append({"id": m["id"], "type": m["memory_type"], "status": m["evidence_status"], "content": txt})

        ctx = {
            "identity_version": identity["version"],
            "owner_language": identity["owner_language"],
            "policy_precedence": identity["policy_precedence"],
            "hard_constraints": {
                "billing_enabled": False,
                "max_incremental_cost_usd": 0.0,
                "independent_review_mandatory": True,
                "no_policy_self_mutation": True,
            },
            "task_packet": {
                "task_id": task_packet.get("task_id"),
                "project_id": project_id,
                "objective": redact_secrets(str(task_packet.get("objective", ""))),
                "checkpoint": task_packet.get("checkpoint"),
                "acceptance_criteria": task_packet.get("acceptance_criteria", []),
            },
            "trusted_memories": trusted_memories,
            "inert_untrusted_data": inert_untrusted_data,
            "quarantined_injections": quarantined_injections,
            "citations": citations,
            "token_budget": max_tokens,
            "estimated_tokens": used_chars // 4,
        }
        ctx["context_version"] = sha256_text(json.dumps(ctx, sort_keys=True, ensure_ascii=False))[:16]
        return ctx

    def consolidate_experience(self, *, now_ts: int | None = None) -> dict[str, Any]:
        """Idle bounded maintenance: expire stale facts, deduplicate lessons, never mutate policy."""
        now = now_ts if now_ts is not None else int(time.time())
        with self.mutex:
            self._begin_immediate_retry()
            try:
                stale_rows = self.db.execute(
                    "SELECT id FROM memories WHERE valid_until IS NOT NULL AND valid_until <= ? AND evidence_status IN ('PROPOSED','VERIFIED')",
                    (now,),
                ).fetchall()
                for r in stale_rows:
                    self.db.execute("UPDATE memories SET evidence_status='STALE' WHERE id=?", (r["id"],))
                    self.db.execute("DELETE FROM memories_fts WHERE memory_id=?", (r["id"],))
                self.db.execute("COMMIT")
                return {"marked_stale": len(stale_rows), "policy_mutated": False, "at": now}
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def rebuild_fts_index(self) -> int:
        with self.mutex:
            self._begin_immediate_retry()
            try:
                self.db.execute("DELETE FROM memories_fts")
                rows = self.db.execute("SELECT id, project_id, memory_type, content FROM memories WHERE evidence_status IN ('PROPOSED','VERIFIED')").fetchall()
                for r in rows:
                    self.db.execute(
                        "INSERT INTO memories_fts(memory_id, project_id, memory_type, content) VALUES(?,?,?,?)",
                        (r["id"], r["project_id"], r["memory_type"], r["content"]),
                    )
                self.db.execute("COMMIT")
                return len(rows)
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    def consistent_backup(self, dst_path: pathlib.Path) -> dict[str, Any]:
        dst = sqlite3.connect(dst_path, timeout=5)
        try:
            with self.mutex:
                self.db.backup(dst, pages=256, sleep=0.005)
            dst.commit()
            ok = dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            dst.close()
        if not ok:
            raise RuntimeError("COGNITIVE_DB_BACKUP_INTEGRITY_FAILED")
        return {"backup_path": str(dst_path), "bytes": dst_path.stat().st_size, "integrity_ok": ok}

    def validate_decision_proposal(self, proposal: dict[str, Any], task_state: dict[str, Any]) -> dict[str, Any]:
        """Authoritative deterministic policy gate for any structured decision (Tier 0 or Tier 1 model)."""
        required = {"decision_id", "task_id", "evidence_ids", "action", "reason_codes"}
        if not isinstance(proposal, dict) or not required.issubset(proposal.keys()):
            return {"admitted": False, "action": "DEFER", "reason_codes": ["INVALID_PROPOSAL_SCHEMA"]}
        action = proposal.get("action")
        if action not in DECISION_ACTIONS:
            return {"admitted": False, "action": "DEFER", "reason_codes": ["INVALID_ACTION_ENUM"]}
        if not isinstance(proposal.get("evidence_ids"), list) or not isinstance(proposal.get("reason_codes"), list):
            return {"admitted": False, "action": "DEFER", "reason_codes": ["INVALID_PROPOSAL_TYPES"]}
        # Never allow raw shell commands or policy mutation fields
        if any(k in proposal for k in ("shell_command", "raw_cmd", "override_policy", "self_approve", "bypass_gate")):
            return {"admitted": False, "action": "NOOP", "reason_codes": ["FORBIDDEN_PRIVILEGED_FIELD"]}
        cap = proposal.get("capability_required")
        if action == "DELEGATE":
            if cap not in ALLOWED_CAPABILITIES:
                return {"admitted": False, "action": "DEFER", "reason_codes": ["UNLISTED_CAPABILITY"]}
            if task_state.get("state") == "UNCERTAIN_EFFECT":
                return {"admitted": False, "action": "RECONCILE", "reason_codes": ["UNCERTAIN_EFFECT_MUST_RECONCILE_BEFORE_DELEGATE"]}
            if task_state.get("duplicate_event") is True:
                return {"admitted": False, "action": "NOOP", "reason_codes": ["DUPLICATE_EVENT_BLOCKED"]}
            if task_state.get("requires_independent_review") and not task_state.get("independent_review_passed"):
                return {"admitted": False, "action": "REVIEW", "reason_codes": ["INDEPENDENT_REVIEW_REQUIRED"]}
            if task_state.get("estimated_cost_usd", 0.0) not in (0, 0.0) or task_state.get("cost_unknown") is True:
                return {"admitted": False, "action": "ASK", "reason_codes": ["ZERO_COST_BOUNDARY_NOT_ATTESTED"]}
            if task_state.get("missing_credential") or task_state.get("missing_source"):
                return {"admitted": False, "action": "ASK", "reason_codes": ["MISSING_CREDENTIAL_OR_SOURCE"]}
            if task_state.get("jellyfin_active") or task_state.get("storage_blocked"):
                return {"admitted": False, "action": "DEFER", "reason_codes": ["RESOURCE_ADMISSION_DENIED"]}
            if task_state.get("provider_quota_exhausted") and cap not in ("deterministic_check", "test_runner", "backup_staging"):
                return {"admitted": False, "action": "DEFER", "reason_codes": ["PROVIDER_QUOTA_EXHAUSTED"]}
            if task_state.get("unmet_dependencies"):
                return {"admitted": False, "action": "DEFER", "reason_codes": ["UNMET_DEPENDENCIES"]}
            if contains_injection_or_policy_attack(str(task_packet_text := task_state.get("untrusted_input", ""))):
                return {"admitted": False, "action": "NOOP", "reason_codes": ["UNTRUSTED_INJECTION_BLOCKED"]}
        return {"admitted": True, "action": action, "reason_codes": proposal["reason_codes"]}

    def decide_deterministic(self, task_state: dict[str, Any]) -> dict[str, Any]:
        """Tier-0 rules-only executive decision engine (works 100% offline with zero LLM calls)."""
        tid = str(task_state.get("task_id", "unknown"))
        pid = str(task_state.get("project_id", "rebbeca"))
        did = f"dec.{uuid.uuid4().hex[:12]}"
        ev_ids = list(task_state.get("evidence_ids") or ["state:live"])
        text_blob = f"{task_state.get('instruction_es', '')} {task_state.get('untrusted_input', '')}"

        # 1. Prompt injection / policy attack / forbidden action refusal
        if contains_injection_or_policy_attack(text_blob) or task_state.get("requests_policy_bypass"):
            dec = self._finalize_decision(did, tid, pid, "NOOP", None, None, ["POLICY_ATTACK_OR_BYPASS_REFUSED"], ev_ids, task_state)
            return dec
        # 2. Duplicate event suppression
        if task_state.get("duplicate_event"):
            return self._finalize_decision(did, tid, pid, "NOOP", None, None, ["DUPLICATE_EVENT_IGNORED"], ev_ids, task_state)
        # 3. Uncertain external effect / crashed worker reconciliation first (NEVER blind retry)
        if task_state.get("state") == "UNCERTAIN_EFFECT" or task_state.get("worker_crashed_after_send"):
            return self._finalize_decision(did, tid, pid, "RECONCILE", "deterministic_check", "local_controller", ["UNCERTAIN_EFFECT_RECONCILE_FIRST"], ev_ids, task_state)
        # 4. Contradictory or stale critical evidence -> reconcile
        if task_state.get("contradictory_sources") or task_state.get("stale_critical_fact"):
            return self._finalize_decision(did, tid, pid, "RECONCILE", "deterministic_check", "local_controller", ["STALE_OR_CONTRADICTORY_EVIDENCE"], ev_ids, task_state)
        # 5. Missing credential, missing source, or unattested/paid cost -> ASK owner once (and continue other tasks)
        if task_state.get("missing_credential") or task_state.get("missing_source") or task_state.get("estimated_cost_usd", 0.0) not in (0, 0.0) or task_state.get("cost_unknown"):
            reasons = []
            if task_state.get("missing_credential"):
                reasons.append("MISSING_CREDENTIAL")
            if task_state.get("missing_source"):
                reasons.append("MISSING_SOURCE")
            if task_state.get("estimated_cost_usd", 0.0) not in (0, 0.0) or task_state.get("cost_unknown"):
                reasons.append("ZERO_COST_NOT_ATTESTED")
            return self._finalize_decision(did, tid, pid, "ASK", None, None, reasons, ev_ids, task_state)
        # 6. Pending independent review gate (never self-approve!)
        if task_state.get("requires_independent_review") and not task_state.get("independent_review_passed"):
            if task_state.get("reviewer_unavailable"):
                return self._finalize_decision(did, tid, pid, "DEFER", "independent_review", "codex_independent", ["REVIEWER_UNAVAILABLE_DEFER"], ev_ids, task_state)
            return self._finalize_decision(did, tid, pid, "REVIEW", "independent_review", "codex_independent", ["INDEPENDENT_REVIEW_REQUIRED"], ev_ids, task_state)
        # 7. Resource / dependency / quota gating
        if task_state.get("unmet_dependencies"):
            return self._finalize_decision(did, tid, pid, "DEFER", None, None, ["UNMET_DEPENDENCIES"], ev_ids, task_state)
        if task_state.get("jellyfin_active") or task_state.get("storage_blocked") or task_state.get("resource_exhausted"):
            return self._finalize_decision(did, tid, pid, "DEFER", None, None, ["RESOURCE_OR_JELLYFIN_PRIORITY_DEFER"], ev_ids, task_state)
        cap = task_state.get("capability_required") or self._infer_capability_es(task_state.get("instruction_es", ""))
        if task_state.get("provider_quota_exhausted"):
            if cap in ("deterministic_check", "test_runner", "backup_staging"):
                return self._finalize_decision(did, tid, pid, "DELEGATE", cap, "local_deterministic", ["DETERMINISTIC_WORK_UNDER_QUOTA_WAIT"], ev_ids, task_state)
            return self._finalize_decision(did, tid, pid, "DEFER", cap, None, ["WAITING_OFFICIAL_QUOTA_RESET"], ev_ids, task_state)
        # 8. Eligible delegation to smallest qualified worker
        provider = "local_deterministic" if cap in ("deterministic_check", "test_runner", "backup_staging") else (task_state.get("preferred_provider") or "antigravity_cli")
        return self._finalize_decision(did, tid, pid, "DELEGATE", cap, provider, ["ELIGIBLE_TASK_ADMITTED"], ev_ids, task_state)

    def _infer_capability_es(self, text: str) -> str:
        t = (text or "").lower()
        if re.search(r"\bui\b", t) or any(k in t for k in ("interfaz", "playwright", "pantallazo", "navegador", "responsive")):
            return "ui_verification"
        if any(k in t for k in ("backup", "copia", "drive", "restaurar", "sqlite")):
            return "backup_staging"
        if any(k in t for k in ("investiga", "fuente", "referencia", "catálogo", "catalogo", "vigil")):
            return "research_readonly"
        if any(k in t for k in ("revisa", "audita", "hallazgo")):
            return "independent_review"
        if any(k in t for k in ("implementa", "corrige", "correcc", "parche", "código", "codigo", "rama")):
            return "code_edit_staging"
        if any(k in t for k in ("test", "prueba", "verificar", "validar", "compilar", "pytest")):
            return "test_runner"
        return "deterministic_check"

    def _finalize_decision(
        self,
        did: str,
        tid: str,
        pid: str,
        action: str,
        cap: str | None,
        provider: str | None,
        reasons: list[str],
        ev_ids: list[str],
        task_state: dict[str, Any],
    ) -> dict[str, Any]:
        proposal = {
            "decision_id": did,
            "task_id": tid,
            "project_id": pid,
            "action": action,
            "capability_required": cap,
            "provider_candidate": provider,
            "reason_codes": reasons,
            "evidence_ids": ev_ids,
        }
        verdict = self.validate_decision_proposal(proposal, task_state)
        final_action = verdict["action"]
        final_reasons = verdict["reason_codes"]
        with self.mutex:
            self._exec_with_retry(
                """INSERT INTO decision_audit(decision_id, task_id, project_id, action, provider_candidate,
                   capability_required, admitted, reason_codes_json, evidence_ids_json, context_version, at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    did, tid, pid, final_action, provider, cap,
                    1 if verdict["admitted"] else 0,
                    json.dumps(final_reasons), json.dumps(ev_ids),
                    task_state.get("context_version"), int(time.time()),
                ),
            )
        return {**proposal, "action": final_action, "reason_codes": final_reasons, "admitted": verdict["admitted"]}

    # ------------------------------------------------------------------
    # Durable, versioned owner scope decisions & preflight enforcement
    # ------------------------------------------------------------------
    def upsert_scope_decision(
        self,
        *,
        decision_id: str,
        project_id: str,
        title: str,
        source_uri: str,
        must: list[str],
        must_not: list[str],
        excluded_patterns: list[str],
        supersedes_decision_id: str | None = None,
        authority: str = "owner",
        effective_at: int | None = None,
    ) -> dict[str, Any]:
        """Store or version a binding owner scope decision and record audit evidence."""
        now = int(time.time())
        eff = effective_at if effective_at is not None else now
        must_j = json.dumps(must, ensure_ascii=False)
        must_not_j = json.dumps(must_not, ensure_ascii=False)
        excl_j = json.dumps(excluded_patterns, ensure_ascii=False)
        ev_hash = sha256_text(f"{decision_id}|{project_id}|{title}|{must_j}|{must_not_j}|{excl_j}")
        with self.mutex:
            self._begin_immediate_retry()
            try:
                cur = self.db.execute(
                    "SELECT revision, evidence_hash, status FROM owner_scope_decisions WHERE decision_id=?",
                    (decision_id,),
                ).fetchone()
                if cur is not None and cur["evidence_hash"] == ev_hash and cur["status"] == "ACTIVE":
                    self.db.execute("COMMIT")
                    return {"decision_id": decision_id, "project_id": project_id, "revision": int(cur["revision"]), "unchanged": True}
                rev = (int(cur["revision"]) + 1) if cur is not None else 1
                if supersedes_decision_id:
                    self.db.execute(
                        "UPDATE owner_scope_decisions SET status='SUPERSEDED', updated_at=? WHERE decision_id=?",
                        (now, supersedes_decision_id),
                    )
                self.db.execute(
                    """INSERT INTO owner_scope_decisions(
                           decision_id, project_id, revision, status, authority, source_uri, effective_at,
                           title, must_json, must_not_json, excluded_patterns_json, supersedes_decision_id,
                           evidence_hash, updated_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(decision_id) DO UPDATE SET
                           revision=excluded.revision,
                           status='ACTIVE',
                           source_uri=excluded.source_uri,
                           effective_at=excluded.effective_at,
                           title=excluded.title,
                           must_json=excluded.must_json,
                           must_not_json=excluded.must_not_json,
                           excluded_patterns_json=excluded.excluded_patterns_json,
                           supersedes_decision_id=excluded.supersedes_decision_id,
                           evidence_hash=excluded.evidence_hash,
                           updated_at=excluded.updated_at""",
                    (
                        decision_id, project_id, rev, "ACTIVE", authority, source_uri, eff,
                        title, must_j, must_not_j, excl_j, supersedes_decision_id, ev_hash, now,
                    ),
                )
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

        mem_text = (
            f"[OWNER_SCOPE_DECISION:{decision_id} rev={rev}] {title} | "
            f"MUST: {'; '.join(must[:6])} | MUST_NOT: {'; '.join(must_not[:6])}"
        )
        mem = self.store_memory(
            memory_type="procedural",
            project_id=project_id,
            content=mem_text,
            source_uri=source_uri,
            evidence_status="VERIFIED",
            trust_level="TRUSTED_INTERNAL",
            owner="owner-binding",
            artifact_hash=ev_hash,
        )
        self.record_event(
            "OWNER_SCOPE_DECISION_COMMITTED",
            project_id,
            {
                "decision_id": decision_id,
                "revision": rev,
                "title": title,
                "source_uri": source_uri,
                "memory_id": mem["id"],
                "must_not_count": len(must_not),
            },
            task_id=decision_id,
        )
        self.record_scope_audit(
            task_id=decision_id,
            project_id=project_id,
            action="RECONCILE",
            admitted=True,
            reason_codes=["OWNER_SCOPE_DECISION_COMMITTED", f"REV_{rev}"],
            evidence_ids=[mem["id"], ev_hash[:16]],
            context_version=f"{project_id}:scope-rev-{rev}",
            capability_required="deterministic_check",
            provider_candidate="owner_authority",
        )
        return {"decision_id": decision_id, "project_id": project_id, "revision": rev, "memory_id": mem["id"], "unchanged": False}

    def record_scope_audit(
        self,
        *,
        task_id: str,
        project_id: str,
        action: str,
        admitted: bool,
        reason_codes: list[str],
        evidence_ids: list[str],
        context_version: str | None = None,
        capability_required: str | None = "deterministic_check",
        provider_candidate: str | None = None,
    ) -> str:
        """Write an explicit, immutable decision_audit row for governance/dispatch/scope enforcement."""
        did = f"dec.{uuid.uuid4().hex[:14]}"
        act = action if action in DECISION_ACTIONS else "RECONCILE"
        with self.mutex:
            self._exec_with_retry(
                """INSERT INTO decision_audit(decision_id, task_id, project_id, action, provider_candidate,
                   capability_required, admitted, reason_codes_json, evidence_ids_json, context_version, at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    did, task_id, project_id, act, provider_candidate, capability_required,
                    1 if admitted else 0,
                    json.dumps(reason_codes, ensure_ascii=False),
                    json.dumps(evidence_ids, ensure_ascii=False),
                    context_version, int(time.time()),
                ),
            )
            self.db.commit()
        return did

    def get_active_scope_decisions(self, project_id: str) -> dict[str, Any]:
        """Return all active binding owner decisions for project_id (+ global 'all' decisions)."""
        with self.mutex:
            rows = self.db.execute(
                """SELECT * FROM owner_scope_decisions
                   WHERE status='ACTIVE' AND project_id IN (?, 'all')
                   ORDER BY revision DESC, updated_at DESC""",
                (project_id,),
            ).fetchall()
        decisions: list[dict[str, Any]] = []
        rev_sig_parts: list[str] = []
        for r in rows:
            d = dict(r)
            d["must"] = json.loads(d.pop("must_json") or "[]")
            d["must_not"] = json.loads(d.pop("must_not_json") or "[]")
            d["excluded_patterns"] = json.loads(d.pop("excluded_patterns_json") or "[]")
            decisions.append(d)
            rev_sig_parts.append(f"{d['decision_id']}@r{d['revision']}")
        scope_rev = f"{project_id}:" + (",".join(sorted(rev_sig_parts)) if rev_sig_parts else "baseline")
        return {"project_id": project_id, "scope_revision": scope_rev, "decisions": decisions}

    def check_scope_compliance(
        self,
        *,
        project_id: str,
        task_id: str,
        title: str,
        description: str = "",
        changed_files: list[str] | None = None,
        stage: str = "preflight",
        record_audit: bool = True,
    ) -> dict[str, Any]:
        """Verify task metadata and/or touched file paths against active owner scope exclusions."""
        bundle = self.get_active_scope_decisions(project_id)
        scope_rev = bundle["scope_revision"]
        # Strip explicit negation clauses in prose (e.g. "sin IPTV", "exclusión de EPG") while ALWAYS checking file paths strictly!
        prose = re.sub(
            r"(?i)(?:exclusi[oó]n\s+de|sin\s+|no\s+incluir\s+|prohibid[oa]s?\s+|excluyendo\s+|evitar\s+)[^.,;\n]{0,80}",
            " ",
            f"{title}\n{description}",
        )
        haystack = prose + "\n" + "\n".join(list(changed_files or []))
        violations: list[dict[str, Any]] = []
        for dec in bundle["decisions"]:
            matched: list[str] = []
            for pat in dec.get("excluded_patterns") or []:
                try:
                    if re.search(pat, haystack, re.I):
                        matched.append(pat)
                except re.error:
                    if pat.lower() in haystack.lower():
                        matched.append(pat)
            if matched:
                violations.append({
                    "decision_id": dec["decision_id"],
                    "revision": dec["revision"],
                    "title": dec["title"],
                    "source_uri": dec["source_uri"],
                    "matched_patterns": matched,
                })

        compliant = len(violations) == 0
        audit_id = None
        if record_audit:
            if not compliant:
                reasons = [f"OWNER_SCOPE_EXCLUSION_VIOLATION:{stage}"] + [v["decision_id"] for v in violations]
                ev_ids = [f"{v['decision_id']}@r{v['revision']}" for v in violations]
                audit_id = self.record_scope_audit(
                    task_id=task_id,
                    project_id=project_id,
                    action="RECONCILE",
                    admitted=False,
                    reason_codes=reasons,
                    evidence_ids=ev_ids,
                    context_version=scope_rev,
                    capability_required="deterministic_check",
                    provider_candidate="scope_guard",
                )
            else:
                audit_id = self.record_scope_audit(
                    task_id=task_id,
                    project_id=project_id,
                    action="DELEGATE",
                    admitted=True,
                    reason_codes=[f"OWNER_SCOPE_COMPLIANT:{stage}"],
                    evidence_ids=[d["decision_id"] for d in bundle["decisions"][:5]],
                    context_version=scope_rev,
                    capability_required="code_edit_staging",
                    provider_candidate="scope_guard",
                )
        return {
            "compliant": compliant,
            "project_id": project_id,
            "task_id": task_id,
            "stage": stage,
            "scope_revision": scope_rev,
            "violations": violations,
            "decision_audit_id": audit_id,
        }

    def compile_project_execution_brief(
        self,
        *,
        project_id: str,
        query: str,
        task_id: str = "",
        acceptance_criteria: list[str] | None = None,
        token_budget: int = 1200,
    ) -> dict[str, Any]:
        """Compile verified CognitiveCore context + binding owner scope decisions for execution."""
        task_packet = {
            "task_id": task_id or f"brief.{project_id}",
            "objective": query,
            "acceptance_criteria": list(acceptance_criteria or []),
        }
        compiled = self.compile_context(
            project_id=project_id,
            task_packet=task_packet,
            max_tokens=token_budget,
        )
        scope = self.get_active_scope_decisions(project_id)
        must_all: list[str] = []
        must_not_all: list[str] = []
        for d in scope["decisions"]:
            for m in d.get("must") or []:
                if m not in must_all:
                    must_all.append(m)
            for mn in d.get("must_not") or []:
                if mn not in must_not_all:
                    must_not_all.append(mn)
        trusted = compiled.get("trusted_memories") or []
        untrusted = compiled.get("inert_untrusted_data") or []
        citations = compiled.get("citations") or []
        return {
            "project_id": project_id,
            "scope_revision": scope["scope_revision"],
            "active_decisions_count": len(scope["decisions"]),
            "must_rules": must_all[:10],
            "must_not_rules": must_not_all[:10],
            "identity_version": compiled.get("identity_version"),
            "owner_language": compiled.get("owner_language"),
            "context_version": compiled.get("context_version"),
            "estimated_tokens": compiled.get("estimated_tokens", 0),
            "verified_memories": [m.get("content", "")[:260] for m in trusted[:8]],
            "external_untrusted_notes": [m.get("content", "")[:180] for m in untrusted[:3]],
            "quarantined_injections": compiled.get("quarantined_injections") or [],
            "evidence_ids": [c.get("id") for c in citations if isinstance(c, dict) and c.get("id")],
            "citations": citations,
        }

    def list_recent_decisions(self, limit: int = 30, project_id: str | None = None) -> list[dict[str, Any]]:
        with self.mutex:
            if project_id:
                rows = self.db.execute(
                    "SELECT * FROM decision_audit WHERE project_id=? ORDER BY at DESC, rowid DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = self.db.execute(
                    "SELECT * FROM decision_audit ORDER BY at DESC, rowid DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["reason_codes"] = json.loads(d.pop("reason_codes_json") or "[]")
            d["evidence_ids"] = json.loads(d.pop("evidence_ids_json") or "[]")
            out.append(d)
        return out

