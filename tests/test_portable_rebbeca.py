"""End-to-end test suite for all 13 unified Rebbeca modules, SVG assets, CLI & API."""
import base64
import json
import secrets
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca import __version__
from rebbeca.assurance import AssuranceEngine
from rebbeca.cognitive_core import CognitiveCore, redact_secrets
from rebbeca.extensions import build_default_registry, narrow_capabilities
from rebbeca.identity import canonical_project, project_scope
from rebbeca.migration import migrate_records_json_to_sqlite
from rebbeca.objectives import init_queue, list_recent, run_next, submit
from rebbeca.optimizer import OptimizationLedger, analyze_directory, evaluate_native_technology, profile_sqlite_queries
from rebbeca.research import ResearchCatalog, ResearchQuarantine
from rebbeca.scheduler import PortableScheduler
from rebbeca.status_page import render
from rebbeca.verification import verify_json


class UnifiedRebbecaTests(unittest.TestCase):
    def test_01_version_brand_and_valid_svg_assets(self):
        self.assertEqual(__version__, "0.6.1")
        for svg in ("assets/rebbeca-logo.svg", "assets/rebbeca-mark.svg"):
            p = ROOT / svg
            self.assertTrue(p.is_file())
            root = ET.fromstring(p.read_text(encoding="utf-8"))
            self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("Rebbeca", (ROOT / "assets/rebbeca-logo.svg").read_text(encoding="utf-8"))

    def test_02_cognitive_core_sqlite_backup_and_redaction(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-cog-") as td:
            db = Path(td) / "state.sqlite3"
            bak = Path(td) / "backup.sqlite3"
            with closing(CognitiveCore(db)) as core:
                core.store_memory(
                    memory_type="procedural",
                    project_id="rebbeca-demo",
                    content="Prefer stdlib SQLite WAL for deterministic state persistence.",
                    source_uri="portable://test",
                    evidence_status="VERIFIED",
                )
                found = core.retrieve_memories(project_id="rebbeca-demo", query="SQLite", limit=5)
                self.assertEqual(len(found), 1)
                self.assertIn("[REDACTED_GOOGLE_KEY]", redact_secrets("token AIza" + "B" * 30))
                b_info = core.consistent_backup(bak)
                self.assertTrue(b_info["integrity_ok"])
                prof = profile_sqlite_queries(db, ["SELECT id FROM memories WHERE project_id='rebbeca-demo'"])
                self.assertEqual(prof["queries_profiled"], 1)

    def test_03_identity_extensions_optimizer_assurance_research_migration_scheduler(self):
        self.assertEqual(canonical_project("ai-infra"), "Rebbeca")
        self.assertEqual(canonical_project("platform-assurance"), "Rebbeca")
        self.assertIn("research", project_scope("Rebbeca"))
        reg = build_default_registry()
        self.assertGreaterEqual(reg.snapshot()["total"], 5)
        self.assertEqual(narrow_capabilities(["deterministic_check", "nonexistent_cap"]), ("deterministic_check",))
        opt = analyze_directory(ROOT / "rebbeca")
        self.assertGreaterEqual(opt["files_scanned"], 12)
        self.assertEqual(opt["security_findings"], 0)
        self.assertEqual(evaluate_native_technology("Rust", measured_latency_ms=10.0, bottleneck_proven=False)["decision"], "REJECT_UNJUSTIFIED_REWRITE")

        with tempfile.TemporaryDirectory(prefix="rebbeca-sub-") as td:
            d = Path(td)
            led = OptimizationLedger(d / "opt.jsonl")
            with self.assertRaises(ValueError):
                led.record(entry_id="bad", target="t", decision="VERIFIED_APPLIED", verifier_passed=False, action="nope")
            led.record(entry_id="good", target="t", decision="VERIFIED_APPLIED", verifier_passed=True, action="ok")
            self.assertEqual(len(led.read_all()), 1)

            obs = AssuranceEngine(d / "assurance.json").record_observation("Rebbeca", "local://test", "ok", "deadbeef")
            self.assertEqual(obs["status"], "VERIFIED_OBSERVATION")

            src_txt = d / "sample.txt"
            src_txt.write_text("ref", encoding="utf-8")
            cat = ResearchCatalog(d / "research.json").catalog_source("ref1", "docs", "MIT", "test", file_path=src_txt)
            self.assertEqual(len(cat["sha256"]), 64)
            qres = ResearchQuarantine(d / "quarantine").isolate_file(src_txt, "sample.txt")
            self.assertEqual(qres["status"], "isolated")

            exp = d / "export.json"
            b64 = base64.b64encode(b"payload-bytes").decode("ascii")
            exp.write_text(json.dumps({"registros": [{"id": "1", "categoria": "doc", "contenido_b64": b64}]}), encoding="utf-8")
            mig = migrate_records_json_to_sqlite(exp, d / "migrated.sqlite3")
            self.assertEqual(mig["records_migrated"], 1)

            sch = PortableScheduler(d / "sched.sqlite3")
            sch.register_job("chk", interval_seconds=60, description="Check")
            ran = sch.run_due({"chk": lambda: ("OK", "done")})
            self.assertEqual(ran[0]["status"], "OK")

    def test_04_cli_quickstart_installer_and_loopback_status_server(self):
        qs = subprocess.run([sys.executable, str(ROOT / "examples/quickstart.py")], capture_output=True, text=True, check=True)
        self.assertIn("Rebbeca quickstart completed cleanly.", qs.stdout)

        with tempfile.TemporaryDirectory(prefix="rebbeca-e2e-") as td:
            base = Path(td)
            install_dir = base / "installed-app"
            data_dir = base / "data"
            data_dir.mkdir(mode=0o700)
            subprocess.run([sys.executable, str(ROOT / "install.py"), str(install_dir)], check=True, capture_output=True, text=True)
            for reqf in ("README.md", "README.es.md", "LICENSE", "NOTICE", "assets/rebbeca-logo.svg", "rebbeca/optimizer.py", "rebbeca/docker_cleanup.py"):
                self.assertTrue((install_dir / reqf).is_file(), f"Missing installed file {reqf}")

            for cmd in (
                ["health"],
                ["analyze", str(install_dir / "rebbeca")],
                ["extensions"],
                ["assurance-record", "demo", "local://demo", "verified", "0" * 64],
                ["assurance-list"],
                ["research-catalog", "ref", "docs", "MIT", "onboarding"],
                ["research-list"],
                ["scheduler-list"],
            ):
                r = subprocess.run([sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), *cmd], cwd=str(install_dir), capture_output=True, text=True, check=True)
                self.assertTrue(len(r.stdout.strip()) >= 2)

            tok = secrets.token_urlsafe(32)
            tok_path = data_dir / "operator.token"
            tok_path.write_text(tok + chr(10), encoding="utf-8")
            tok_path.chmod(0o600)

            proc = subprocess.Popen(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "serve-status", "--port", "0", "--lang", "es"],
                cwd=str(install_dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                port = int(json.loads(proc.stdout.readline().strip())["port"])
                base_url = f"http://127.0.0.1:{port}"
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(base_url + "/api/v1/objectives", timeout=5)
                self.assertEqual(ctx.exception.code, 401)
                auth = base64.b64encode(f"operator:{tok}".encode()).decode()
                import re as _re
                with urllib.request.urlopen(urllib.request.Request(base_url + "/", headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    html_doc = resp.read().decode()
                    self.assertIn("Objetivos de Rebbeca", html_doc)
                    m_csrf = _re.search(r'name="csrf-token" content="([^"]+)"', html_doc)
                    self.assertIsNotNone(m_csrf)
                    csrf_tok = m_csrf.group(1)

                with urllib.request.urlopen(urllib.request.Request(base_url + "/api/v1/auth/providers", headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    pdata = json.loads(resp.read().decode())
                    self.assertIn("codex_cli", pdata["providers"])

                with self.assertRaises(urllib.error.HTTPError) as csrf_err:
                    req_bad = urllib.request.Request(
                        base_url + "/api/v1/auth/save-key",
                        data=json.dumps({"provider": "gemini_api_key", "secret": "demo-value-123456"}).encode(),
                        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    urllib.request.urlopen(req_bad, timeout=5)
                self.assertEqual(csrf_err.exception.code, 403)

                req_save = urllib.request.Request(
                    base_url + "/api/v1/auth/save-key",
                    data=json.dumps({"provider": "gemini_api_key", "secret": "demo-value-123456"}).encode(),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json", "X-Rebbeca-CSRF": csrf_tok},
                    method="POST",
                )
                with urllib.request.urlopen(req_save, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    saved = json.loads(resp.read().decode())
                    self.assertTrue(saved["configured"])
                    self.assertNotIn("demo-value-123456", json.dumps(saved))

                req_del = urllib.request.Request(
                    base_url + "/api/v1/auth/delete-key",
                    data=json.dumps({"provider": "gemini_api_key"}).encode(),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json", "X-Rebbeca-CSRF": csrf_tok},
                    method="POST",
                )
                with urllib.request.urlopen(req_del, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertFalse(json.loads(resp.read().decode())["configured"])

                with urllib.request.urlopen(urllib.request.Request(base_url + "/api/v1/model-selector/policy", headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    mpol = json.loads(resp.read().decode())
                    self.assertTrue(mpol["dynamic_selection_enabled"])

                with urllib.request.urlopen(
                    urllib.request.Request(
                        base_url + "/api/v1/model-selector/decide?provider=codex_cli&stage=VERIFICATION_AND_HARDENING&attempt=2&agentic=1",
                        headers={"Authorization": f"Basic {auth}"},
                    ),
                    timeout=5,
                ) as resp:
                    self.assertEqual(resp.status, 200)
                    mdec = json.loads(resp.read().decode())
                    self.assertEqual(mdec["variant"], "flagship")
                    self.assertEqual(mdec["effort"], "xhigh")

                cli_sel = subprocess.run(
                    [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "select-model",
                     "--provider", "antigravity_cli", "--stage", "DESIGN_AND_SPEC", "--headroom", "0.10"],
                    cwd=str(install_dir), capture_output=True, text=True, check=True,
                )
                sel_json = json.loads(cli_sel.stdout)
                self.assertEqual(sel_json["quota_mode"], "conserve")
                self.assertEqual(sel_json["effort"], "medium")

                # Specialized agents CRUD and isolated threads over loopback HTTP
                with urllib.request.urlopen(urllib.request.Request(base_url + "/api/agents", headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    ag_list = json.loads(resp.read().decode())["agents"]
                    self.assertIn("general", {a["id"] for a in ag_list})
                    self.assertGreaterEqual(len(ag_list), 4)

                req_ag = urllib.request.Request(
                    base_url + "/api/agents",
                    data=json.dumps({
                        "action": "create",
                        "name": "Security Auditor",
                        "role": "Static security checks",
                        "system_prompt": "Focus strictly on input validation and SQL parameterization.",
                        "effort_preference": "high",
                        "auto_enqueue": False,
                    }).encode(),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json", "X-Rebbeca-CSRF": csrf_tok},
                    method="POST",
                )
                with urllib.request.urlopen(req_ag, timeout=5) as resp:
                    self.assertEqual(resp.status, 201)
                    created_ag = json.loads(resp.read().decode())["agent"]
                    self.assertFalse(created_ag["auto_enqueue"])

                req_msg = urllib.request.Request(
                    base_url + "/api/chat",
                    data=json.dumps({"agent_id": created_ag["id"], "text": "Audit SQL queries"}).encode(),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json", "X-Rebbeca-CSRF": csrf_tok},
                    method="POST",
                )
                with urllib.request.urlopen(req_msg, timeout=5) as resp:
                    self.assertEqual(resp.status, 201)

                with urllib.request.urlopen(urllib.request.Request(base_url + "/api/chat?agent=general", headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    gen_msgs = json.loads(resp.read().decode())["messages"]
                    self.assertEqual(gen_msgs, [])

                with urllib.request.urlopen(urllib.request.Request(base_url + "/api/chat?agent=" + created_ag["id"], headers={"Authorization": f"Basic {auth}"}), timeout=5) as resp:
                    spec_msgs = json.loads(resp.read().decode())["messages"]
                    self.assertEqual(len(spec_msgs), 1)

                readme_top = (ROOT / "README.md").read_text(encoding="utf-8")
                self.assertIn('<h1 align="center">Rebbeca</h1>', readme_top)
                self.assertNotIn("KLØRTEK Rebbeca", readme_top)
                self.assertNotIn("Rebbeca logo", readme_top)
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()

    def test_autonomous_model_variant_effort_selector(self):
        from rebbeca.model_selector import get_selection_policy_snapshot, select_model_strategy

        simple = select_model_strategy(provider="gemini_free", stage="AUDIT_AND_PLAN", prompt="check status")
        self.assertEqual(simple["variant"], "economy")
        self.assertEqual(simple["effort"], "low")
        self.assertEqual(simple["thinking_budget"], 0)

        retry = select_model_strategy(
            provider="codex_cli",
            stage="VERIFICATION_AND_HARDENING",
            title="Refactor concurrency lock and TLS verification",
            attempt=3,
            prior_error="TIMEOUT",
            is_agentic=True,
        )
        self.assertEqual(retry["variant"], "flagship")
        self.assertEqual(retry["effort"], "xhigh")
        self.assertIn(retry["model"], ("gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra"))

        agy = select_model_strategy(
            provider="antigravity_cli",
            stage="STAGED_IMPLEMENTATION",
            antigravity_models_override=["gemini-4-argon-high", "gemini-3.8-flash-medium", "gemini-3.7-flash-medium"],
        )
        self.assertEqual(agy["model"], "gemini-3.7-flash-medium")
        self.assertEqual(get_selection_policy_snapshot()["dynamic_selection_enabled"], True)

    def test_agent_provider_selection_and_docker_cleanup_guard(self):
        from rebbeca.agents import AgentStore, resolve_provider_chain
        from rebbeca.docker_cleanup import (
            ephemeral_label_args,
            is_rebbeca_ephemeral_container,
            cleanup_ephemeral_container,
        )

        with tempfile.TemporaryDirectory(prefix="rebbeca-ag-prov-") as td:
            store = AgentStore(Path(td))
            single = store.create_agent({
                "name": "Codex Specialist",
                "system_prompt": "Run targeted code analysis strictly with Codex.",
                "allowed_providers": ["codex_cli"],
                "model_preference": "gpt-6.1-sol",
            })
            self.assertEqual(single["allowed_providers"], ["codex_cli"])
            self.assertEqual(single["provider_mode"], "single")
            self.assertEqual(resolve_provider_chain(single), ("codex_cli",))

            multi = store.update_agent(single["id"], {
                "allowed_providers": ["codex_cli", "gemini_cli"],
            })
            self.assertEqual(multi["allowed_providers"], ["codex_cli", "gemini_cli"])
            self.assertEqual(multi["provider_mode"], "custom")
            self.assertEqual(resolve_provider_chain(multi), ("codex_cli", "gemini_cli"))

            all_mode = store.update_agent(single["id"], {"allowed_providers": ["all"]})
            self.assertEqual(all_mode["allowed_providers"], ["all"])
            self.assertEqual(all_mode["provider_mode"], "all")
            self.assertIsNone(resolve_provider_chain(all_mode))

            with self.assertRaises(ValueError):
                store.create_agent({
                    "name": "Bad Provider",
                    "system_prompt": "Invalid provider test prompt here.",
                    "allowed_providers": ["unknown_ai"],
                })

        args = ephemeral_label_args("unit-smoke", "run-1")
        self.assertIn("com.klortek.rebbeca.ephemeral=true", args)
        self.assertIn("com.klortek.rebbeca.managed=rebbeca-test", args)
        self.assertTrue(is_rebbeca_ephemeral_container("rebbeca-test-abc123"))
        self.assertFalse(is_rebbeca_ephemeral_container("user-app"))
        self.assertFalse(
            is_rebbeca_ephemeral_container(
                "rebbeca-test-spoof",
                {"net.unraid.docker.managed": "dockerman", "com.klortek.rebbeca.ephemeral": "true"},
            )
        )
        res = cleanup_ephemeral_container("user-app")
        self.assertTrue(res["skipped_protected"])

if __name__ == "__main__":
    unittest.main()
