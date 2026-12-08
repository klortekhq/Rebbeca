#!/usr/bin/python3
"""Runnable 60-second walkthrough of KLORTEK REBBECA without external dependencies."""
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

from rebbeca.cognitive_core import CognitiveCore


def _run_cli(data_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "rebbeca", "--data-dir", str(data_dir), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rebbeca-quickstart-") as td:
        data_dir = Path(td) / "data"
        data_dir.mkdir(mode=0o700)

        print("1. Health check:")
        print("  ", _run_cli(data_dir, "health"))

        print("2. Register project 'example' and copy fixture:")
        print("  ", _run_cli(data_dir, "register", "example"))
        fixture_dst = data_dir / "projects" / "example" / "settings.json"
        shutil.copyfile(ROOT / "examples" / "sample_settings.json", fixture_dst)

        print("3. Deterministic JSON verification:")
        print("  ", _run_cli(data_dir, "verify-json", "example", "settings.json", "enabled"))

        print("4. Submit objective & process queue:")
        print("  ", _run_cli(data_dir, "submit", "example", "settings.json", "enabled"))
        print("  ", _run_cli(data_dir, "run-next"))
        print("  ", _run_cli(data_dir, "objectives"))

        print("5. Export bilingual static HTML dashboard:")
        html_out = data_dir / "status-es.html"
        html_out.write_text(_run_cli(data_dir, "status-html", "--lang", "es"), encoding="utf-8")
        print("  ", {"html_file": str(html_out), "bytes": html_out.stat().st_size})

        print("6. CognitiveCore store, FTS5 retrieve & consistent online backup:")
        backup_path = Path(td) / "backup-state.sqlite3"
        with closing(CognitiveCore(data_dir / "state.sqlite3")) as core:
            stored = core.store_memory(
                memory_type="procedural",
                project_id="example",
                content="Quickstart verified FTS5 search and JSON verification cleanly.",
                source_uri="quickstart://demo",
                evidence_status="VERIFIED",
            )
            hits = core.retrieve_memories(project_id="example", query="FTS5 search", limit=3)
            b_res = core.consistent_backup(backup_path)
        print("  ", json.dumps({
            "memory_id": stored["id"],
            "fts_hits": len(hits),
            "backup_ok": backup_path.is_file(),
            "backup_info": b_res,
        }))

    print("REBBECA quickstart completed cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
