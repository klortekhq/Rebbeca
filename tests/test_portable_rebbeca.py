"""Portable stdlib unit & SQLite provenance tests for KLORTEK REBBECA."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca.cognitive_core import CognitiveCore, redact_secrets
from rebbeca.objectives import init_queue, list_recent, run_next, submit
from rebbeca.status_page import render
from rebbeca.verification import verify_json


class PortableRebbecaTests(unittest.TestCase):
    def test_cognitive_core_isolated_sqlite_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-cog-") as td:
            db = Path(td) / "cognitive-portable.sqlite3"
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
                self.assertGreaterEqual(len(found), 1)
                self.assertIn("SQLite", found[0]["content"])
                self.assertIn("[REDACTED_GOOGLE_KEY]", redact_secrets("token AIza" + "B" * 30))
            finally:
                core.close()

    def test_objectives_queue_verification_and_status_page(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-obj-") as td:
            root = Path(td)
            proj_dir = root / "projects" / "demo-app"
            proj_dir.mkdir(parents=True)
            (proj_dir / "health.json").write_text(json.dumps({"ok": True, "service": "demo"}), encoding="utf-8")
            core = CognitiveCore(root / "core.sqlite3")
            try:
                init_queue(core)
                sub = submit(core, "demo-app", "health.json", "ok")
                self.assertEqual(sub["state"], "pending")
                res = run_next(core, root)
                self.assertEqual(res["state"], "verified")
                rows = list_recent(core)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["state"], "verified")
                ver = verify_json(core, root, "demo-app", "health.json", "ok")
                self.assertEqual(ver["status"], "verified")
                html_es = render(core, language="es")
                self.assertIn("Objetivos de REBBECA", html_es)
            finally:
                core.close()


if __name__ == "__main__":
    unittest.main()
