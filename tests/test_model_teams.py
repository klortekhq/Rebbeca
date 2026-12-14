"""Tests for adaptive heterogeneous model-team contracts, handoff evaluation & CLI."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca.model_teams import (
    CANDIDATE_TEAM_ARCHETYPES,
    ExecutionReceipt,
    TaskPacket,
    TeamProfileTracker,
    evaluate_handoff_feedback,
)


class ModelTeamsTests(unittest.TestCase):
    def _sample_packet(self, *, feedback_policy: str = "neutral_actionable", max_retries: int = 3) -> TaskPacket:
        return TaskPacket(
            objective_id="obj.sample.1",
            role="executor",
            model_id="local-default",
            provider_id="llama_cpp",
            reasoning_effort="medium",
            source_revision="rev-001",
            allowed_files=("src/app.py",),
            dependency_contracts=("tests/test_app.py must pass",),
            expected_artifact="Patched src/app.py",
            verification_commands=("python -m unittest discover -s tests",),
            budget_tokens=4096,
            max_retries=max_retries,
            privacy_class="local_only",
            feedback_policy=feedback_policy,
        )

    def test_task_packet_validation_rejects_invalid_inputs(self):
        bad_cmds = TaskPacket(
            objective_id="obj-1",
            role="executor",
            model_id="m",
            provider_id="p",
            reasoning_effort="low",
            source_revision="r1",
            allowed_files=("a.py",),
            dependency_contracts=(),
            expected_artifact="a.py",
            verification_commands=(),
            budget_tokens=1000,
        )
        with self.assertRaises(ValueError):
            bad_cmds.validate()

        for bad_kw in (
            {"max_retries": 6},
            {"feedback_policy": "flatter_user"},
            {"privacy_class": "unrestricted_leak"},
            {"budget_tokens": 0},
        ):
            pkt = TaskPacket(
                objective_id="obj-1",
                role="executor",
                model_id="m",
                provider_id="p",
                reasoning_effort="low",
                source_revision="r1",
                allowed_files=("a.py",),
                dependency_contracts=(),
                expected_artifact="a.py",
                verification_commands=("pytest",),
                budget_tokens=bad_kw.get("budget_tokens", 1000),
                max_retries=bad_kw.get("max_retries", 3),
                privacy_class=bad_kw.get("privacy_class", "local_only"),
                feedback_policy=bad_kw.get("feedback_policy", "neutral_actionable"),
            )
            with self.assertRaises(ValueError):
                pkt.validate()

    def test_handoff_anti_sycophancy_and_retry_stop_conditions(self):
        pkt_pos = self._sample_packet(feedback_policy="evidence_based_positive", max_retries=3)
        pkt_neu = self._sample_packet(feedback_policy="neutral_actionable", max_retries=3)

        # Even if verifier_passed=True mistakenly, empty changed_files forces NO_CODE_CHANGES_DELIVERED
        fake_pass = ExecutionReceipt(
            objective_id="obj.sample.1",
            run_id="r1",
            model_id="local-default",
            provider_id="llama_cpp",
            role="executor",
            changed_files=(),
            diff_sha256="",
            verifier_passed=True,
            verifier_rc=0,
        )
        res_empty = evaluate_handoff_feedback(pkt_pos, fake_pass)
        self.assertFalse(res_empty["accepted"])
        self.assertEqual(res_empty["failure_class"], "NO_CODE_CHANGES_DELIVERED")
        self.assertEqual(res_empty["decision"], "RETRY_WITH_FEEDBACK")
        self.assertNotIn("great", res_empty["feedback"].lower())
        self.assertNotIn("verified delivery accepted", res_empty["feedback"].lower())

        # Repeated identical failure fingerprint triggers ESCALATE_OR_STOP immediately
        res_repeat = evaluate_handoff_feedback(
            pkt_pos,
            fake_pass,
            prior_failure_fingerprints=[res_empty["failure_fingerprint"]],
        )
        self.assertEqual(res_repeat["decision"], "ESCALATE_OR_STOP")
        self.assertEqual(res_repeat["stop_reason"], "REPEATED_FAILURE_FINGERPRINT")

        # Max retries stop condition with distinct failure fingerprints
        unit_fail = ExecutionReceipt(
            objective_id="obj.sample.1",
            run_id="r3",
            model_id="local-default",
            provider_id="llama_cpp",
            role="executor",
            changed_files=("src/app.py",),
            diff_sha256="abc123",
            verifier_passed=False,
            verifier_rc=1,
            failure_class="UNITTEST_FAILED",
        )
        res_max = evaluate_handoff_feedback(pkt_neu, unit_fail, prior_failure_fingerprints=["fp1", "fp2"])
        self.assertEqual(res_max["decision"], "ESCALATE_OR_STOP")
        self.assertEqual(res_max["stop_reason"], "MAX_RETRIES_REACHED")

        # Genuine verified pass accepted under both feedback policies cleanly
        real_pass = ExecutionReceipt(
            objective_id="obj.sample.1",
            run_id="r4",
            model_id="local-default",
            provider_id="llama_cpp",
            role="executor",
            changed_files=("src/app.py",),
            diff_sha256="deadbeef",
            verifier_passed=True,
            verifier_rc=0,
        )
        acc_pos = evaluate_handoff_feedback(pkt_pos, real_pass)
        acc_neu = evaluate_handoff_feedback(pkt_neu, real_pass)
        self.assertTrue(acc_pos["accepted"])
        self.assertEqual(acc_pos["decision"], "ACCEPT")
        self.assertTrue(acc_neu["accepted"])
        self.assertNotEqual(acc_pos["feedback"], acc_neu["feedback"])

    def test_team_profile_tracker_gating_staleness_and_pareto(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-teams-") as td:
            db = Path(td) / "model_teams.sqlite3"
            with closing(TeamProfileTracker(db)) as tracker:
                # Team A: < min_samples -> INSUFFICIENT_SAMPLES
                for _ in range(2):
                    tracker.record_trial(
                        team_id="qualified_free_executor",
                        task_category="python_fix",
                        planner_spec="planner-med",
                        executor_spec="free-route",
                        baseline_revision="rev-1",
                        accepted=True,
                        latency_ms=400,
                        cost_usd=0.0,
                    )

                # Team B: >= min_samples, high success, zero cost, slightly higher latency -> Pareto
                for _ in range(3):
                    tracker.record_trial(
                        team_id="single_local_verified",
                        task_category="python_fix",
                        planner_spec="local-default",
                        executor_spec="local-default",
                        baseline_revision="rev-1",
                        accepted=True,
                        input_tokens=1000,
                        cached_tokens=600,
                        output_tokens=100,
                        latency_ms=1200,
                        cost_usd=0.0,
                    )

                # Team C: >= min_samples, fast, nonzero cost, same accuracy -> also Pareto!
                for _ in range(3):
                    tracker.record_trial(
                        team_id="heterogeneous_planner_executor",
                        task_category="python_fix",
                        planner_spec="planner-med",
                        executor_spec="executor-xhigh",
                        baseline_revision="rev-1",
                        accepted=True,
                        latency_ms=300,
                        cost_usd=0.02,
                    )

                # Team D: >= min_samples, low success -> REJECTED_LOW_SUCCESS
                for ok_flag, fail_cls in ((False, "NO_CODE_CHANGES_DELIVERED"), (False, "UNITTEST_FAILED"), (True, "")):
                    tracker.record_trial(
                        team_id="planner_local_executor",
                        task_category="python_fix",
                        planner_spec="weak-planner",
                        executor_spec="local-default",
                        baseline_revision="rev-1",
                        accepted=ok_flag,
                        failure_class=fail_cls,
                        latency_ms=900,
                        cost_usd=0.01,
                    )

                ranked = tracker.rank_teams("python_fix", min_samples=3, current_revision="rev-1")
                self.assertEqual(ranked["fallback_team"], "single_local_verified")
                by_id = {t["team_id"]: t for t in ranked["teams"]}
                self.assertEqual(by_id["qualified_free_executor"]["qualification_state"], "INSUFFICIENT_SAMPLES")
                self.assertEqual(by_id["single_local_verified"]["qualification_state"], "QUALIFIED")
                self.assertEqual(by_id["single_local_verified"]["cache_reuse_ratio"], 0.6)
                self.assertEqual(by_id["heterogeneous_planner_executor"]["qualification_state"], "QUALIFIED")
                self.assertEqual(by_id["planner_local_executor"]["qualification_state"], "REJECTED_LOW_SUCCESS")
                self.assertEqual(by_id["planner_local_executor"]["no_code_rate"], 0.3333)
                pareto_ids = {p["team_id"] for p in ranked["pareto_frontier"]}
                self.assertEqual(pareto_ids, {"single_local_verified", "heterogeneous_planner_executor"})

                # Changing current_revision marks rev-1 profiles stale
                stale_ranked = tracker.rank_teams("python_fix", min_samples=3, current_revision="rev-2")
                self.assertEqual(stale_ranked["pareto_frontier"], [])
                for row in stale_ranked["teams"]:
                    self.assertTrue(row["stale"])
                    self.assertEqual(row["qualification_state"], "STALE_NEEDS_REQUALIFICATION")

    def test_installed_bundle_exposes_cache_and_team_cli_commands(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-cache-cli-") as td:
            base = Path(td).resolve()
            install_dir = base / "installed"
            data_dir = base / "data"
            cache_dir = base / "cache"
            target_dir = base / "sample-src"
            target_dir.mkdir(parents=True)
            (target_dir / "module.py").write_text("def handle_cache_key(val):\n    return val\n", encoding="utf-8")

            subprocess.run(
                [sys.executable, "-X", "utf8", str(ROOT / "install.py"), str(install_dir),
                 "--init-db", "--data-dir", str(data_dir)],
                capture_output=True, encoding="utf-8", errors="replace", check=True,
            )
            self.assertTrue((install_dir / "rebbeca" / "cache_engine.py").is_file())
            self.assertTrue((install_dir / "rebbeca" / "model_teams.py").is_file())

            idx_res = subprocess.run(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "--cache-dir", str(cache_dir),
                 "index-code", str(target_dir), "--query", "handle_cache_key"],
                cwd=str(install_dir), capture_output=True, text=True, check=True,
            )
            idx_data = json.loads(idx_res.stdout)
            self.assertEqual(idx_data["indexed"], 1)
            self.assertEqual(idx_data["focused_context"]["matched_symbols"][0]["name"], "handle_cache_key")

            cache_res = subprocess.run(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "--cache-dir", str(cache_dir), "cache-stats"],
                cwd=str(install_dir), capture_output=True, text=True, check=True,
            )
            cache_data = json.loads(cache_res.stdout)
            self.assertEqual(cache_data["entries"], 0)
            self.assertGreater(cache_data["max_bytes"], 0)

            teams_res = subprocess.run(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "team-profiles", "--category", "coding"],
                cwd=str(install_dir), capture_output=True, text=True, check=True,
            )
            teams_data = json.loads(teams_res.stdout)
            self.assertEqual(len(teams_data["archetypes"]), len(CANDIDATE_TEAM_ARCHETYPES))
            self.assertEqual(teams_data["ranking"]["fallback_team"], "single_local_verified")


if __name__ == "__main__":
    unittest.main()
