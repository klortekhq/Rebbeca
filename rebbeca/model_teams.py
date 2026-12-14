"""Portable heterogeneous model-team contracts, handoff evaluation & trial tracking."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from typing import Any

CANDIDATE_TEAM_ARCHETYPES: tuple[dict[str, Any], ...] = (
    {
        "team_id": "single_local_verified",
        "planner_role": "local_default",
        "executor_role": "local_default",
        "verifier": "deterministic_tests",
        "requires_cloud": False,
        "status": "BASELINE_OFFLINE",
        "notes": "Offline local inference paired with deterministic tools and independent verification.",
    },
    {
        "team_id": "planner_local_executor",
        "planner_role": "strong_planner",
        "executor_role": "local_default",
        "verifier": "deterministic_tests",
        "requires_cloud": True,
        "status": "CANDIDATE_BOUNDED_LOCAL",
        "notes": "Strong planner prepares scoped packets for bounded local edits.",
    },
    {
        "team_id": "heterogeneous_planner_executor",
        "planner_role": "planner_medium_effort",
        "executor_role": "executor_xhigh_effort",
        "verifier": "independent_verifier",
        "requires_cloud": True,
        "status": "HYPOTHESIS_REQUIRES_MEASUREMENT",
        "notes": "Distinct planner and executor models with explicit reasoning effort; measure cost and quality.",
    },
    {
        "team_id": "qualified_free_executor",
        "planner_role": "strong_planner",
        "executor_role": "qualified_zero_cost_route",
        "verifier": "deterministic_tests",
        "requires_cloud": True,
        "status": "CANDIDATE_ZERO_COST_ROUTE",
        "notes": "Routes eligible sanitized packets to verified zero-cost external endpoints.",
    },
    {
        "team_id": "local_researcher_strong_executor",
        "planner_role": "local_index_researcher",
        "executor_role": "strong_implementer",
        "verifier": "independent_verifier",
        "requires_cloud": True,
        "status": "CANDIDATE_HYBRID_INDEXING",
        "notes": "Local indexing and symbol extraction narrow context before remote implementation.",
    },
)

VALID_FEEDBACK_POLICIES: frozenset[str] = frozenset({
    "neutral_actionable",
    "evidence_based_positive",
})

VALID_PRIVACY_CLASSES: frozenset[str] = frozenset({
    "local_only",
    "sanitized_external",
    "public_only",
})


@dataclass(frozen=True)
class TaskPacket:
    """Scoped handoff specification defining boundaries, verification and budget."""

    objective_id: str
    role: str
    model_id: str
    provider_id: str
    reasoning_effort: str
    source_revision: str
    allowed_files: tuple[str, ...]
    dependency_contracts: tuple[str, ...]
    expected_artifact: str
    verification_commands: tuple[str, ...]
    budget_tokens: int
    max_retries: int = 3
    privacy_class: str = "local_only"
    feedback_policy: str = "neutral_actionable"

    def validate(self) -> None:
        for name, val in (
            ("objective_id", self.objective_id),
            ("role", self.role),
            ("model_id", self.model_id),
            ("provider_id", self.provider_id),
            ("source_revision", self.source_revision),
            ("expected_artifact", self.expected_artifact),
        ):
            if not str(val).strip():
                raise ValueError(f"TaskPacket.{name} must be non-empty.")
        if not self.verification_commands or not all(str(c).strip() for c in self.verification_commands):
            raise ValueError("TaskPacket.verification_commands must include at least one command.")
        if not 1 <= int(self.max_retries) <= 5:
            raise ValueError("TaskPacket.max_retries must be between 1 and 5.")
        if int(self.budget_tokens) <= 0:
            raise ValueError("TaskPacket.budget_tokens must be positive.")
        if self.feedback_policy not in VALID_FEEDBACK_POLICIES:
            raise ValueError(f"Unsupported feedback_policy: {self.feedback_policy!r}")
        if self.privacy_class not in VALID_PRIVACY_CLASSES:
            raise ValueError(f"Unsupported privacy_class: {self.privacy_class!r}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExecutionReceipt:
    """Measured execution result and verification metrics for a single attempt."""

    objective_id: str
    run_id: str
    model_id: str
    provider_id: str
    role: str
    changed_files: tuple[str, ...]
    diff_sha256: str
    verifier_passed: bool
    verifier_rc: int
    failure_class: str = ""
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0
    peak_ram_mib: float = 0.0

    def failure_fingerprint(self) -> str:
        eff_class = self.failure_class.strip() or ("VERIFIED_OK" if self.verifier_passed and self.verifier_rc == 0 else "VERIFICATION_FAILED")
        payload = json.dumps(
            {
                "failure_class": eff_class,
                "changed_files": sorted(self.changed_files),
                "verifier_rc": int(self.verifier_rc),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def evaluate_handoff_feedback(
    packet: TaskPacket,
    receipt: ExecutionReceipt,
    *,
    prior_failure_fingerprints: list[str] | None = None,
    requires_code_changes: bool = True,
) -> dict[str, Any]:
    """Enforce evidence-backed acceptance without sycophancy or infinite retries."""
    packet.validate()
    priors = list(prior_failure_fingerprints or [])
    has_code_delta = bool(receipt.changed_files) and bool(str(receipt.diff_sha256).strip())

    effective_failure = receipt.failure_class.strip()
    accepted = bool(receipt.verifier_passed and int(receipt.verifier_rc) == 0)
    if requires_code_changes and not has_code_delta:
        accepted = False
        effective_failure = "NO_CODE_CHANGES_DELIVERED"

    if accepted:
        msg = (
            f"Verified delivery accepted: {len(receipt.changed_files)} file(s) changed "
            f"with verifier exit code 0."
            if packet.feedback_policy == "evidence_based_positive"
            else f"Accepted with verifier rc=0 across {len(receipt.changed_files)} file(s)."
        )
        return {
            "accepted": True,
            "decision": "ACCEPT",
            "failure_class": "",
            "failure_fingerprint": "",
            "feedback_policy": packet.feedback_policy,
            "feedback": msg,
        }

    if not effective_failure:
        effective_failure = "VERIFICATION_FAILED"
    effective_receipt = ExecutionReceipt(
        objective_id=receipt.objective_id,
        run_id=receipt.run_id,
        model_id=receipt.model_id,
        provider_id=receipt.provider_id,
        role=receipt.role,
        changed_files=receipt.changed_files,
        diff_sha256=receipt.diff_sha256,
        verifier_passed=False,
        verifier_rc=receipt.verifier_rc,
        failure_class=effective_failure,
        input_tokens=receipt.input_tokens,
        cached_tokens=receipt.cached_tokens,
        output_tokens=receipt.output_tokens,
        latency_ms=receipt.latency_ms,
        cost_usd=receipt.cost_usd,
        peak_ram_mib=receipt.peak_ram_mib,
    )
    fp = effective_receipt.failure_fingerprint()
    prior_same = sum(1 for item in priors if item == fp)
    attempt_num = len(priors) + 1

    if prior_same >= 1:
        return {
            "accepted": False,
            "decision": "ESCALATE_OR_STOP",
            "stop_reason": "REPEATED_FAILURE_FINGERPRINT",
            "failure_class": effective_failure,
            "failure_fingerprint": fp,
            "feedback_policy": packet.feedback_policy,
            "feedback": (
                f"Stop retry loop: repeated failure {effective_failure} "
                f"(fingerprint {fp}, verifier rc={receipt.verifier_rc})."
            ),
        }

    if attempt_num >= packet.max_retries:
        return {
            "accepted": False,
            "decision": "ESCALATE_OR_STOP",
            "stop_reason": "MAX_RETRIES_REACHED",
            "failure_class": effective_failure,
            "failure_fingerprint": fp,
            "feedback_policy": packet.feedback_policy,
            "feedback": (
                f"Escalating after {attempt_num}/{packet.max_retries} failed attempts; "
                f"last failure {effective_failure} (rc={receipt.verifier_rc})."
            ),
        }

    if effective_failure == "NO_CODE_CHANGES_DELIVERED":
        action_hint = f"Modify allowed files ({', '.join(packet.allowed_files) or packet.expected_artifact}) and supply a concrete diff."
    else:
        action_hint = f"Fix failure {effective_failure} (verifier rc={receipt.verifier_rc}) and re-run verification."

    return {
        "accepted": False,
        "decision": "RETRY_WITH_FEEDBACK",
        "stop_reason": "",
        "failure_class": effective_failure,
        "failure_fingerprint": fp,
        "feedback_policy": packet.feedback_policy,
        "feedback": f"Rejected ({effective_failure}, rc={receipt.verifier_rc}). {action_hint}",
    }


def _qualify_state(samples: int, min_samples: int, accepted_rate: float, stale: bool) -> str:
    if samples >= min_samples and accepted_rate >= 0.6 and not stale:
        return "QUALIFIED"
    if stale:
        return "STALE_NEEDS_REQUALIFICATION"
    if samples < min_samples:
        return "INSUFFICIENT_SAMPLES"
    return "REJECTED_LOW_SUCCESS"


def _compute_pareto_ids(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    qualified = [e for e in entries if e["qualification_state"] == "QUALIFIED"]
    pareto: list[dict[str, Any]] = []
    for cand in qualified:
        cand_cost = cand["avg_cost_per_accepted"] if cand["avg_cost_per_accepted"] is not None else float("inf")
        dominated = False
        for other in qualified:
            if other is cand:
                continue
            other_cost = other["avg_cost_per_accepted"] if other["avg_cost_per_accepted"] is not None else float("inf")
            better_or_eq = (
                other["accepted_rate"] >= cand["accepted_rate"]
                and other_cost <= cand_cost
                and other["avg_latency_ms"] <= cand["avg_latency_ms"]
            )
            strictly_better = (
                other["accepted_rate"] > cand["accepted_rate"]
                or other_cost < cand_cost
                or other["avg_latency_ms"] < cand["avg_latency_ms"]
            )
            if better_or_eq and strictly_better:
                dominated = True
                break
        if not dominated:
            pareto.append({
                "team_id": cand["team_id"],
                "planner_spec": cand["planner_spec"],
                "executor_spec": cand["executor_spec"],
                "feedback_policy": cand["feedback_policy"],
            })
    return pareto


class TeamProfileTracker:
    """Versioned SQLite tracker evaluating heterogeneous model-team combinations."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS team_trials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                team_id TEXT NOT NULL,
                task_category TEXT NOT NULL,
                planner_spec TEXT NOT NULL,
                executor_spec TEXT NOT NULL,
                feedback_policy TEXT NOT NULL,
                baseline_revision TEXT NOT NULL,
                accepted INTEGER NOT NULL,
                failure_class TEXT NOT NULL,
                retries INTEGER NOT NULL,
                input_tokens INTEGER NOT NULL,
                cached_tokens INTEGER NOT NULL,
                output_tokens INTEGER NOT NULL,
                latency_ms INTEGER NOT NULL,
                cost_usd REAL NOT NULL,
                peak_ram_mib REAL NOT NULL,
                recorded_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_team_trials_cat ON team_trials(task_category, team_id);
            """
        )
        self.conn.commit()

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def __enter__(self) -> TeamProfileTracker:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def record_trial(
        self,
        *,
        team_id: str,
        task_category: str,
        planner_spec: str,
        executor_spec: str,
        baseline_revision: str,
        accepted: bool,
        feedback_policy: str = "neutral_actionable",
        failure_class: str = "",
        retries: int = 0,
        input_tokens: int = 0,
        cached_tokens: int = 0,
        output_tokens: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        peak_ram_mib: float = 0.0,
        recorded_at: float | None = None,
    ) -> int:
        if not str(team_id).strip() or not str(task_category).strip() or not str(baseline_revision).strip():
            raise ValueError("team_id, task_category, and baseline_revision are required.")
        if feedback_policy not in VALID_FEEDBACK_POLICIES:
            raise ValueError(f"Unsupported feedback_policy: {feedback_policy!r}")
        cur = self.conn.execute(
            """
            INSERT INTO team_trials(
                team_id, task_category, planner_spec, executor_spec, feedback_policy,
                baseline_revision, accepted, failure_class, retries, input_tokens,
                cached_tokens, output_tokens, latency_ms, cost_usd, peak_ram_mib, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                team_id.strip(),
                task_category.strip(),
                planner_spec.strip(),
                executor_spec.strip(),
                feedback_policy,
                baseline_revision.strip(),
                1 if accepted else 0,
                failure_class.strip(),
                int(retries),
                int(input_tokens),
                int(cached_tokens),
                int(output_tokens),
                int(latency_ms),
                float(cost_usd),
                float(peak_ram_mib),
                float(time.time() if recorded_at is None else recorded_at),
            ),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def rank_teams(
        self,
        task_category: str,
        *,
        min_samples: int = 3,
        current_revision: str | None = None,
    ) -> dict[str, Any]:
        rows = self.conn.execute(
            """
            SELECT team_id, planner_spec, executor_spec, feedback_policy, baseline_revision,
                   accepted, failure_class, input_tokens, cached_tokens, latency_ms, cost_usd
            FROM team_trials
            WHERE task_category=?
            ORDER BY id ASC
            """,
            (task_category,),
        ).fetchall()

        buckets: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for team_id, planner_spec, executor_spec, fb_policy, rev, acc, fail_cls, in_tok, c_tok, lat_ms, cost in rows:
            key = (team_id, planner_spec, executor_spec, fb_policy)
            b = buckets.setdefault(
                key,
                {
                    "samples": 0,
                    "accepted": 0,
                    "no_code": 0,
                    "input_tokens": 0,
                    "cached_tokens": 0,
                    "latency_sum": 0,
                    "cost_sum": 0.0,
                    "latest_revision": rev,
                },
            )
            b["samples"] += 1
            b["accepted"] += int(acc)
            if fail_cls == "NO_CODE_CHANGES_DELIVERED":
                b["no_code"] += 1
            b["input_tokens"] += int(in_tok)
            b["cached_tokens"] += int(c_tok)
            b["latency_sum"] += int(lat_ms)
            b["cost_sum"] += float(cost)
            b["latest_revision"] = rev

        teams: list[dict[str, Any]] = []
        for (team_id, planner_spec, executor_spec, fb_policy), b in buckets.items():
            samples = b["samples"]
            acc_rate = round(b["accepted"] / samples, 4)
            no_code_rate = round(b["no_code"] / samples, 4)
            avg_lat = round(b["latency_sum"] / samples, 2)
            avg_cost = round(b["cost_sum"] / b["accepted"], 6) if b["accepted"] > 0 else None
            cache_ratio = round(b["cached_tokens"] / max(1, b["input_tokens"]), 4)
            stale = current_revision is not None and b["latest_revision"] != current_revision
            qual = _qualify_state(samples, min_samples, acc_rate, stale)
            teams.append({
                "team_id": team_id,
                "planner_spec": planner_spec,
                "executor_spec": executor_spec,
                "feedback_policy": fb_policy,
                "latest_revision": b["latest_revision"],
                "samples": samples,
                "accepted_rate": acc_rate,
                "no_code_rate": no_code_rate,
                "avg_latency_ms": avg_lat,
                "avg_cost_per_accepted": avg_cost,
                "cache_reuse_ratio": cache_ratio,
                "stale": stale,
                "qualification_state": qual,
            })

        teams.sort(
            key=lambda t: (
                0 if t["qualification_state"] == "QUALIFIED" else 1,
                -t["accepted_rate"],
                t["avg_cost_per_accepted"] if t["avg_cost_per_accepted"] is not None else float("inf"),
                t["avg_latency_ms"],
            )
        )
        return {
            "task_category": task_category,
            "min_samples": int(min_samples),
            "current_revision": current_revision,
            "fallback_team": "single_local_verified",
            "pareto_frontier": _compute_pareto_ids(teams),
            "teams": teams,
        }
