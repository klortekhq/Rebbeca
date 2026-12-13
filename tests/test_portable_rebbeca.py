"""End-to-end test suite for all 13 unified Rebbeca modules, SVG assets, CLI & API."""
import base64
import hashlib
import json
import os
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
        self.assertEqual(__version__, "0.7.0")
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
        qs = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "examples/quickstart.py")],
            capture_output=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(qs.returncode, 0, qs.stderr)
        self.assertIn("Rebbeca quickstart completed cleanly.", qs.stdout)

        with tempfile.TemporaryDirectory(prefix="rebbeca-e2e-") as td:
            base = Path(td).resolve()
            install_dir = base / "installed-app"
            data_dir = base / "data"
            data_dir.mkdir(mode=0o700)
            installer = subprocess.run(
                [sys.executable, "-X", "utf8", str(ROOT / "install.py"), str(install_dir),
                 "--init-db", "--data-dir", str(data_dir)],
                capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(installer.returncode, 0, installer.stderr)
            self.assertTrue((data_dir / "state.sqlite3").is_file())
            self.assertTrue((data_dir / "settings.json").is_file())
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
                self.assertNotIn("KLØRTEK " + "Rebbeca", readme_top)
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

    def test_05_portable_config_env_overrides_and_unicode_paths(self):
        from rebbeca.config import CONFIG_SCHEMA_VERSION, load_config, migrate_config, resolve_storage_layout, save_config

        migrated = migrate_config({"data_dir": "/tmp/legacy-data", "language": "es"})
        self.assertEqual(migrated["schema_version"], CONFIG_SCHEMA_VERSION)
        self.assertEqual(migrated["paths"]["data_dir"], "/tmp/legacy-data")
        self.assertEqual(migrated["language"], "es")

        with tempfile.TemporaryDirectory(prefix="rebbeca-cfg-español-") as td:
            base = Path(td)
            cfg_p = base / "cfg-ñ" / "settings.json"
            save_config(cfg_p, {"schema_version": 1, "language": "es"})
            self.assertEqual(load_config(cfg_p)["schema_version"], CONFIG_SCHEMA_VERSION)

            env_bak = {k: os.environ.get(k) for k in ("REBBECA_DATA_DIR", "REBBECA_MODELS_DIR", "REBBECA_LANG")}
            try:
                os.environ["REBBECA_DATA_DIR"] = str(base / "datos-áéí")
                os.environ["REBBECA_MODELS_DIR"] = str(base / "modelos-local")
                os.environ["REBBECA_LANG"] = "es"
                layout = resolve_storage_layout(config_file=cfg_p)
                layout.ensure_directories()
                self.assertEqual(layout.data_dir, (base / "datos-áéí").absolute())
                self.assertEqual(layout.models_dir, (base / "modelos-local").absolute())
                self.assertEqual(layout.language, "es")
                self.assertTrue(layout.models_dir.is_dir())
            finally:
                for k, v in env_bak.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_06_hardware_discovery_and_8_adaptive_profiles(self):
        from rebbeca.hardware import RESOURCE_PROFILES, detect_hardware, select_resource_profile

        self.assertEqual(len(RESOURCE_PROFILES), 8)
        hw = detect_hardware(ROOT)
        self.assertIn(hw["os_family"], ("linux", "windows", "macos"))
        self.assertGreaterEqual(hw["logical_cpus"], 1)
        self.assertGreater(hw["mem_total_mib"], 0)

        pi_hw = {"mem_total_mib": 2048, "mem_available_mib": 1200, "logical_cpus": 4, "gpus": [], "os_family": "linux", "cpu_arch": "arm64"}
        pi_prof = select_resource_profile(pi_hw)
        self.assertEqual(pi_prof["profile"], "ultra_light")
        clamped = select_resource_profile(pi_hw, override="workstation")
        self.assertTrue(clamped["override_clamped"])
        self.assertEqual(clamped["profile"], "ultra_light")

        ws_hw = {"mem_total_mib": 65536, "mem_available_mib": 48000, "logical_cpus": 16, "gpus": [{"vendor": "nvidia", "vram_mib": 24576}], "os_family": "linux", "cpu_arch": "x86_64"}
        ws_prof = select_resource_profile(ws_hw)
        self.assertEqual(ws_prof["profile"], "dedicated_inference")
        self.assertTrue(ws_prof["gpu_offload_admissible"])

    def test_07_backend_neutral_local_llm_offline_guard_and_checksums(self):
        from rebbeca.hardware import detect_hardware, select_resource_profile
        from rebbeca.local_llm import (
            INFERENCE_ENGINES,
            LOCAL_DEFAULT_ALIAS,
            LocalInferenceAdapter,
            detect_inference_engines,
            recommend_local_model,
            verify_artifact_sha256,
        )

        self.assertGreaterEqual(len(INFERENCE_ENGINES), 14)
        hw = detect_hardware(ROOT)
        eng = detect_inference_engines(hw)
        self.assertEqual(eng["alias"], LOCAL_DEFAULT_ALIAS)
        self.assertTrue(eng["cpu_baseline_available"])
        rec = recommend_local_model(select_resource_profile(hw), eng)
        self.assertEqual(rec["alias"], "local-default")
        self.assertTrue(rec["offline_capable"])

        ok_client = LocalInferenceAdapter(endpoint="http://127.0.0.1:18434", offline_mode=True)
        self.assertEqual(ok_client.model_alias, "local-default")
        with self.assertRaises(ValueError):
            LocalInferenceAdapter(endpoint="https://api.example.com/v1", offline_mode=True)

        with tempfile.TemporaryDirectory(prefix="rebbeca-gguf-") as td:
            blob = Path(td) / "demo.gguf"
            data = b"GGUF-DEMO-WEIGHTS"
            blob.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            self.assertTrue(verify_artifact_sha256(blob, digest)["verified"])
            with self.assertRaises(ValueError):
                verify_artifact_sha256(blob, "0" * 64)

    def test_08_platform_lifecycle_protected_workloads_and_recoverable_upgrades(self):
        from rebbeca.cognitive_core import CognitiveCore
        from rebbeca.config import resolve_storage_layout, save_config
        from rebbeca.lifecycle import (
            ProtectedWorkloadPolicy,
            create_upgrade_snapshot,
            detect_service_managers,
            evaluate_resource_admission,
            generate_service_spec,
            rollback_upgrade_snapshot,
            verify_upgrade_snapshot,
        )

        mgrs = detect_service_managers()
        self.assertTrue(mgrs["user_foreground"])
        pol = ProtectedWorkloadPolicy(protected_names=("jellyfin", "postgres"), min_free_ram_mib=1024, min_free_disk_gib=5.0)
        self.assertEqual(pol.validate(), [])

        adm_quiet = evaluate_resource_admission({"mem_available_mib": 4096, "free_disk_gib": 50.0}, pol)
        self.assertEqual(adm_quiet["state"], "NORMAL")
        self.assertTrue(adm_quiet["heavy_workloads_admitted"])

        adm_prot = evaluate_resource_admission({"mem_available_mib": 4096, "free_disk_gib": 50.0}, pol, active_workloads=["postgres"])
        self.assertEqual(adm_prot["state"], "WORKLOAD_PROTECTED")
        self.assertFalse(adm_prot["heavy_workloads_admitted"])

        with tempfile.TemporaryDirectory(prefix="rebbeca-up-#%-") as td:
            base = Path(td).resolve()
            layout = resolve_storage_layout(
                data_dir=base / "data",
                models_dir=base / "models",
                workspace_dir=base / "ws",
                backups_dir=base / "bak",
                cache_dir=base / "cache",
                config_file=base / "data" / "settings.json",
                language="en",
            )
            layout.ensure_directories()
            save_config(layout.config_file, {"language": "en"})
            core = CognitiveCore(layout.data_dir / "state.sqlite3")
            stored = core.store_memory(memory_type="semantic", project_id="demo", content="v1 baseline memory", source_uri="test://v1")
            core.close()

            for mgr_target in ("systemd_user", "windows_task_scheduler", "macos_launchd", "docker_compose", "unraid_boot"):
                spec = generate_service_spec(mgr_target, layout)
                self.assertTrue(spec["content"])

            snap = create_upgrade_snapshot(layout, "0.7.0")
            snap_dir = Path(snap["snapshot_dir"])
            self.assertTrue(verify_upgrade_snapshot(snap_dir)["verified"])

            core2 = CognitiveCore(layout.data_dir / "state.sqlite3")
            core2.db.execute("DELETE FROM memories WHERE id=?", (stored["id"],))
            core2.db.commit()
            core2.close()

            with closing(CognitiveCore(layout.data_dir / "state.sqlite3")):
                with self.assertRaisesRegex(ValueError, "close or recover"):
                    rollback_upgrade_snapshot(snap_dir, layout)

            restored = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "rebbeca", "--data-dir", str(layout.data_dir),
                 "rollback-snapshot", str(snap_dir)],
                cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(restored.returncode, 0, restored.stderr)
            rb = json.loads(restored.stdout)
            self.assertTrue(rb["rolled_back"])
            core3 = CognitiveCore(layout.data_dir / "state.sqlite3")
            rows = core3.db.execute("SELECT id FROM memories WHERE id=?", (stored["id"],)).fetchall()
            core3.close()
            self.assertEqual(len(rows), 1)

    def test_09_optional_integrations_and_security_boundaries(self):
        from rebbeca.extensions import ExtensionContract, build_optional_integrations_registry

        opt = build_optional_integrations_registry().snapshot()
        self.assertEqual(opt["total"], 8)
        self.assertEqual(opt["enabled_count"], 0)
        for ext in opt["extensions"]:
            self.assertFalse(ext["enabled"])
            self.assertEqual(ext["resource_requirements"]["max_ram_mib"], 0)

        bad = ExtensionContract(
            extension_id="bad.ext",
            kind="container",
            description="Unsafe docker socket request",
            capabilities=("deterministic_check",),
            permissions=("host_docker_socket",),
        )
        self.assertTrue(any("FORBIDDEN_PERMISSIONS" in i for i in bad.validate()))

    def test_10_universal_installer_wizard_and_zero_private_leakage_audit(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-dry-") as td:
            dry = subprocess.run(
                [sys.executable, str(ROOT / "install.py"), str(Path(td) / "stage"), "--dry-run", "--offline", "--json"],
                cwd=str(ROOT), capture_output=True, text=True, check=True,
            )
            report = json.loads(dry.stdout)
            self.assertTrue(report["dry_run"])
            self.assertEqual(len(report["steps"]), 14)
            self.assertEqual(report["steps"]["13_local_inference_probe"]["download_auth"], "SKIPPED_REQUIRES_EXPLICIT_AUTHORIZATION")

        # Zero private NAS leakage or forbidden branding checks across all tracked/repo files
        forbidden_tokens = [
            "/" + "mnt/user/",
            "/" + "boot/config/",
            "Server" + "TvQ",
            "KLØRTEK " + "Rebbeca",
            "KLORTEK " + "Rebbeca",
        ]
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
                continue
            if path.suffix in (".py", ".md", ".yml", ".yaml", ".toml", ".json", ".svg"):
                txt = path.read_text(encoding="utf-8", errors="replace")
                for tok in forbidden_tokens:
                    self.assertNotIn(tok, txt, f"Forbidden leak token {tok!r} in {path}")
        self.assertEqual((ROOT / ".github/FUNDING.yml").read_text(encoding="utf-8"), "buy_me_a_coffee: klortekhq\n")
        self.assertTrue((ROOT / "docs/COMPATIBILITY_MATRIX.md").is_file())
        self.assertTrue((ROOT / "docker-compose.yml").is_file())
        ci_txt = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertEqual(ci_txt, (ROOT / "docs/ci-workflow.yml").read_text(encoding="utf-8"))
        for runner, system, arch in (
            ("ubuntu-latest", "Linux", "X64"),
            ("ubuntu-24.04-arm", "Linux", "ARM64"),
            ("windows-latest", "Windows", "X64"),
            ("windows-11-arm", "Windows", "ARM64"),
            ("macos-15-intel", "Darwin", "X64"),
            ("macos-15", "Darwin", "ARM64"),
        ):
            with self.subTest(runner=runner):
                self.assertIn(f"- {{runner: {runner}, system: {system}, arch: {arch}}}", ci_txt)
        self.assertIn("Confirm runner and Python architecture", ci_txt)

if __name__ == "__main__":
    unittest.main()
