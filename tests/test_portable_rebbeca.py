"""End-to-end portable stdlib, CLI, installer, and loopback API tests for KLORTEK REBBECA."""
import base64
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca import __version__
from rebbeca.cognitive_core import CognitiveCore, redact_secrets
from rebbeca.objectives import init_queue, list_recent, run_next, submit
from rebbeca.status_page import render
from rebbeca.verification import verify_json


class PortableRebbecaTests(unittest.TestCase):
    def test_01_cognitive_core_sqlite_backup_and_redaction(self):
        self.assertEqual(__version__, "0.2.0")
        with tempfile.TemporaryDirectory(prefix="rebbeca-cog-") as td:
            db = Path(td) / "cognitive-portable.sqlite3"
            bak = Path(td) / "backup.sqlite3"
            core = CognitiveCore(db)
            try:
                core.store_memory(
                    memory_type="procedural",
                    project_id="rebbeca-demo",
                    content="Prefer stdlib SQLite WAL for deterministic state persistence.",
                    source_uri="portable://test",
                    evidence_status="VERIFIED",
                )
                found = core.retrieve_memories(project_id="rebbeca-demo", query="SQLite", limit=5)
                self.assertEqual(len(found), 1)
                self.assertIn("SQLite", found[0]["content"])
                self.assertIn("[REDACTED_GOOGLE_KEY]", redact_secrets("token AIza" + "B" * 30))
                b_info = core.consistent_backup(bak)
                self.assertTrue(bak.is_file())
                self.assertTrue(b_info["integrity_ok"])
            finally:
                core.close()

    def test_02_objectives_queue_verification_and_status_page(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-obj-") as td:
            root = Path(td)
            proj_dir = root / "projects" / "demo-app"
            proj_dir.mkdir(parents=True)
            (proj_dir / "health.json").write_text(json.dumps({"ok": True, "service": "demo"}), encoding="utf-8")
            with closing(CognitiveCore(root / "core.sqlite3")) as core:
                init_queue(core)
                sub = submit(core, "demo-app", "health.json", "ok")
                self.assertEqual(sub["state"], "pending")
                res = run_next(core, root)
                self.assertEqual(res["state"], "verified")
                rows = list_recent(core)
                self.assertEqual(len(rows), 1)
                ver = verify_json(core, root, "demo-app", "health.json", "ok")
                self.assertEqual(ver["status"], "verified")
                html_es = render(core, language="es")
                self.assertIn("Objetivos de REBBECA", html_es)

    def test_03_full_cli_and_quickstart_e2e(self):
        qs = subprocess.run([sys.executable, str(ROOT / "examples/quickstart.py")], capture_output=True, text=True, check=True)
        self.assertIn("REBBECA quickstart completed cleanly.", qs.stdout)

    def test_04_isolated_installer_and_loopback_status_server(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-e2e-") as td:
            base = Path(td)
            install_dir = base / "installed-app"
            data_dir = base / "data"
            data_dir.mkdir(mode=0o700)
            subprocess.run([sys.executable, str(ROOT / "install.py"), str(install_dir)], check=True, capture_output=True, text=True)
            for doc in ("README.md", "README.es.md", "LICENSE", "NOTICE", "docs/GETTING_STARTED.md", "docs/GUIA_INICIO.md"):
                self.assertTrue((install_dir / doc).is_file(), f"Missing installed doc {doc}")

            hc = subprocess.run(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "health"],
                cwd=str(install_dir), capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(hc.stdout)["status"], "ok")

            # Prepare operator.token and verify HTTP Basic Auth + /api/v1/objectives + HTML /
            tok = secrets.token_urlsafe(32)
            tok_path = data_dir / "operator.token"
            tok_path.write_text(tok + chr(10), encoding="utf-8")
            tok_path.chmod(0o600)

            proc = subprocess.Popen(
                [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), "serve-status", "--port", "0", "--lang", "en"],
                cwd=str(install_dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                listen_line = proc.stdout.readline().strip()
                info = json.loads(listen_line)
                port = int(info["port"])
                base_url = f"http://127.0.0.1:{port}"
                # Unauthorized request must return 401
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(base_url + "/api/v1/objectives", timeout=5)
                self.assertEqual(ctx.exception.code, 401)
                # Authorized request must return 200 JSON & HTML
                auth = base64.b64encode(f"operator:{tok}".encode()).decode()
                req_api = urllib.request.Request(base_url + "/api/v1/objectives", headers={"Authorization": f"Basic {auth}"})
                with urllib.request.urlopen(req_api, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("objectives", json.loads(resp.read().decode()))
                req_html = urllib.request.Request(base_url + "/", headers={"Authorization": f"Basic {auth}"})
                with urllib.request.urlopen(req_html, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn("REBBECA objectives", resp.read().decode())
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()


if __name__ == "__main__":
    unittest.main()
