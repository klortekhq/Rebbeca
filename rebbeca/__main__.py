"""Rebbeca CLI: memory core, verification, optimizer, assurance, research & loopback dashboard."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import stat

from .assurance import AssuranceEngine
from .cognitive_core import CognitiveCore
from .extensions import build_default_registry
from .model_selector import get_selection_policy_snapshot, select_model_strategy
from .objectives import init_queue, list_recent, run_next, submit
from .optimizer import analyze_directory
from .research import ResearchCatalog
from .scheduler import PortableScheduler
from .status_page import render
from .status_server import serve
from .verification import verify_json


def data_root(value):
    directory = Path(value).expanduser().absolute()
    source = Path(__file__).resolve().parents[1]
    if directory.resolve() != directory or directory.is_relative_to(source):
        raise ValueError("Use a dedicated data directory outside the source tree.")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = directory.stat()
    if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) != 0o700:
        raise ValueError("The data directory must belong to this user and have mode 0700.")
    db = directory / "state.sqlite3"
    for suffix in ("", "-wal", "-shm", "-journal"):
        file = Path(str(db) + suffix)
        if file.is_symlink() or (file.exists() and (
            not file.is_file() or file.stat().st_nlink != 1 or file.stat().st_uid != os.getuid()
        )):
            raise ValueError("The data directory contains an unsafe database file.")
    return directory


def project_id(value):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", value):
        raise argparse.ArgumentTypeError("Use a lowercase project ID.")
    return value


def main():
    parser = argparse.ArgumentParser(description="Rebbeca CLI")
    parser.add_argument("--data-dir", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health")
    register = commands.add_parser("register")
    register.add_argument("project", type=project_id)
    verify = commands.add_parser("verify-json")
    verify.add_argument("project", type=project_id)
    verify.add_argument("fixture")
    verify.add_argument("required_key")
    enqueue = commands.add_parser("submit")
    enqueue.add_argument("project", type=project_id)
    enqueue.add_argument("fixture")
    enqueue.add_argument("required_key")
    commands.add_parser("run-next")
    commands.add_parser("objectives")
    page = commands.add_parser("status-html")
    page.add_argument("--lang", choices=("es", "en"), default="es")
    live = commands.add_parser("serve-status")
    live.add_argument("--lang", choices=("es", "en"), default="es")
    live.add_argument("--port", type=int, default=8765)

    # Integrated unified subsystem commands
    opt = commands.add_parser("analyze")
    opt.add_argument("target_dir", type=Path)
    commands.add_parser("extensions")
    a_rec = commands.add_parser("assurance-record")
    a_rec.add_argument("target_id")
    a_rec.add_argument("source_url")
    a_rec.add_argument("notes")
    a_rec.add_argument("fixture_sha256")
    commands.add_parser("assurance-list")
    r_cat = commands.add_parser("research-catalog")
    r_cat.add_argument("name")
    r_cat.add_argument("source_type")
    r_cat.add_argument("license_type")
    r_cat.add_argument("purpose")
    commands.add_parser("research-list")
    commands.add_parser("scheduler-list")
    sel_m = commands.add_parser("select-model")
    sel_m.add_argument("--provider", default="codex_cli")
    sel_m.add_argument("--stage", default="STAGED_IMPLEMENTATION")
    sel_m.add_argument("--tier", default="")
    sel_m.add_argument("--title", default="")
    sel_m.add_argument("--prompt", default="")
    sel_m.add_argument("--attempt", type=int, default=1)
    sel_m.add_argument("--prior-error", default="")
    sel_m.add_argument("--rca-category", default="")
    sel_m.add_argument("--headroom", type=float, default=1.0)
    sel_m.add_argument("--provider-used", type=float, default=0.0)
    sel_m.add_argument("--agentic", action="store_true")
    sel_m.add_argument("--selfrepair", action="store_true")
    sel_m.add_argument("--policy", action="store_true")

    args = parser.parse_args()
    os.umask(0o077)
    try:
        directory = data_root(args.data_dir)
        with closing(CognitiveCore(directory / "state.sqlite3")) as core:
            init_queue(core)
            if args.command == "health":
                result = {"status": core.db.execute("PRAGMA quick_check").fetchone()[0], "mode": "local"}
            elif args.command == "register":
                workspace = directory / "projects" / args.project
                if workspace.resolve() != workspace:
                    raise ValueError("Project paths must not contain symbolic links.")
                workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
                result = {"project": args.project, "workspace": str(workspace)}
            elif args.command == "verify-json":
                result = verify_json(core, directory, args.project, args.fixture, args.required_key)
            elif args.command == "submit":
                workspace = directory / "projects" / args.project
                if workspace.resolve() != workspace or not workspace.is_dir():
                    raise ValueError("Register the project first.")
                result = submit(core, args.project, args.fixture, args.required_key)
            elif args.command == "run-next":
                result = run_next(core, directory)
            elif args.command == "objectives":
                result = list_recent(core)
            elif args.command == "analyze":
                tdir = args.target_dir.resolve()
                if not tdir.is_dir():
                    raise ValueError("Target directory must exist.")
                result = analyze_directory(tdir)
            elif args.command == "extensions":
                result = build_default_registry().snapshot()
            elif args.command == "assurance-record":
                eng = AssuranceEngine(directory / "assurance-observations.json")
                result = eng.record_observation(args.target_id, args.source_url, args.notes, args.fixture_sha256)
            elif args.command == "assurance-list":
                result = AssuranceEngine(directory / "assurance-observations.json").list_observations()
            elif args.command == "research-catalog":
                cat = ResearchCatalog(directory / "research-catalog.json")
                result = cat.catalog_source(args.name, args.source_type, args.license_type, args.purpose)
            elif args.command == "research-list":
                result = ResearchCatalog(directory / "research-catalog.json").load()
            elif args.command == "scheduler-list":
                result = PortableScheduler(directory / "scheduler.sqlite3").list_jobs()
            elif args.command == "select-model":
                if args.policy:
                    result = get_selection_policy_snapshot()
                else:
                    result = select_model_strategy(
                        provider=args.provider,
                        stage=args.stage,
                        tier=args.tier,
                        title=args.title,
                        prompt=args.prompt,
                        attempt=args.attempt,
                        prior_error=args.prior_error,
                        rca_category=args.rca_category,
                        is_agentic=bool(args.agentic),
                        is_selfrepair=bool(args.selfrepair),
                        headroom_ratio=args.headroom,
                        provider_used_ratio=args.provider_used,
                    )
            elif args.command == "serve-status":
                if not 0 <= args.port <= 65535:
                    raise ValueError("Invalid port.")
                serve(core, directory, args.port, args.lang)
                return
            elif args.command == "status-html":
                print(render(core, args.lang))
                return
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"{exc.__class__.__name__}: {exc}" + chr(10))


if __name__ == "__main__":
    main()
