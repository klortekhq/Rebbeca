#!/usr/bin/python3
"""Runnable 60-second walkthrough of unified Rebbeca (all integrated subsystems)."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca.assurance import AssuranceEngine
from rebbeca.cognitive_core import CognitiveCore
from rebbeca.extensions import build_default_registry
from rebbeca.identity import canonical_project
from rebbeca.migration import migrate_records_json_to_sqlite
from rebbeca.optimizer import analyze_directory
from rebbeca.research import ResearchCatalog
from rebbeca.scheduler import PortableScheduler


def _run_cli(data_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "rebbeca", "--data-dir", str(data_dir), *args],
        cwd=str(ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode:
        # These commands use only the demo's temporary data and synthetic inputs.
        detail = proc.stderr.strip().replace(str(data_dir), "<demo-data>").replace(str(ROOT), "<source>")
        raise RuntimeError(f"Demo command {args[0]} exited with code {proc.returncode}:\n{detail[-4000:]}")
    return proc.stdout.strip()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rebbeca-quickstart-") as td:
        base = Path(td).resolve()
        data_dir = base / "data"
        data_dir.mkdir(mode=0o700)

        print("1. Health check & canonical identity:")
        print("  ", _run_cli(data_dir, "health"), "canonical(ai-infra)=", canonical_project("ai-infra"))

        print("2. Register project 'example' and verify JSON contract:")
        _run_cli(data_dir, "register", "example")
        fixture_dst = data_dir / "projects" / "example" / "settings.json"
        shutil.copyfile(ROOT / "examples" / "sample_settings.json", fixture_dst)
        print("  ", _run_cli(data_dir, "verify-json", "example", "settings.json", "enabled"))

        print("3. Deterministic queue & HTML export:")
        _run_cli(data_dir, "submit", "example", "settings.json", "enabled")
        print("  ", _run_cli(data_dir, "run-next"))
        html_out = data_dir / "status-es.html"
        html_out.write_text(_run_cli(data_dir, "status-html", "--lang", "es"), encoding="utf-8")

        print("4. CognitiveCore FTS5 & online consistent backup:")
        backup_path = base / "backup-state.sqlite3"
        with closing(CognitiveCore(data_dir / "state.sqlite3")) as core:
            stored = core.store_memory(
                memory_type="procedural",
                project_id="example",
                content="Quickstart verified FTS5 search and unified modules.",
                source_uri="quickstart://demo",
                evidence_status="VERIFIED",
            )
            hits = core.retrieve_memories(project_id="example", query="FTS5", limit=3)
            b_res = core.consistent_backup(backup_path)

        print("5. Unified modules (optimizer, extensions, assurance, research, migration, scheduler):")
        opt = analyze_directory(ROOT / "rebbeca")
        ext = build_default_registry().snapshot()
        obs = AssuranceEngine(data_dir / "assurance.json").record_observation("example", "local://quickstart", "ok", stored["id"])
        cat = ResearchCatalog(data_dir / "research.json").catalog_source("stdlib-sqlite", "docs", "MIT", "offline reference")
        exp_json = base / "legacy-export.json"
        exp_json.write_text(json.dumps({"records": [{"id": "rec-1", "category": "demo", "content": "hello"}]}), encoding="utf-8")
        mig = migrate_records_json_to_sqlite(exp_json, data_dir / "migrated.sqlite3")
        sch = PortableScheduler(data_dir / "scheduler.sqlite3")
        sch.register_job("health", interval_seconds=60, description="Check health")
        due = sch.run_due({"health": lambda: ("OK", "healthy")})

        print("  ", json.dumps({
            "memory_id": stored["id"],
            "fts_hits": len(hits),
            "backup_ok": b_res["integrity_ok"],
            "optimizer_files": opt["files_scanned"],
            "extensions_total": ext["total"],
            "assurance_status": obs["status"],
            "research_sha_mode": cat["license_type"],
            "migrated_records": mig["records_migrated"],
            "scheduler_ran": len(due),
        }))

    print("Rebbeca quickstart completed cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
