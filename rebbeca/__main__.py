"""Rebbeca CLI: portable core, hardware discovery, local-default LLM, lifecycle & loopback dashboard."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import stat

from .assurance import AssuranceEngine
from .cache_engine import DeterministicResultCache, IncrementalSymbolIndex
from .cognitive_core import CognitiveCore
from .config import resolve_storage_layout
from .extensions import build_default_registry, build_optional_integrations_registry
from .hardware import detect_hardware, select_resource_profile
from .lifecycle import (
    ProtectedWorkloadPolicy,
    create_upgrade_snapshot,
    detect_service_managers,
    evaluate_resource_admission,
    generate_service_spec,
    rollback_upgrade_snapshot,
    verify_upgrade_snapshot,
)
from .local_llm import detect_inference_engines, recommend_local_model
from .model_selector import get_selection_policy_snapshot, select_model_strategy
from .model_teams import CANDIDATE_TEAM_ARCHETYPES, TeamProfileTracker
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
    mode = 0o700 if os.name == "posix" else 0o755
    directory.mkdir(mode=mode, parents=True, exist_ok=True)
    metadata = directory.stat()
    if os.name == "posix" and (metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) != 0o700):
        raise ValueError("The data directory must belong to this user and have mode 0700.")
    db = directory / "state.sqlite3"
    for suffix in ("", "-wal", "-shm", "-journal"):
        file = Path(str(db) + suffix)
        if file.is_symlink():
            raise ValueError("The data directory contains an unsafe database file.")
        if file.exists():
            st = file.stat()
            if not file.is_file():
                raise ValueError("The data directory contains an unsafe database file.")
            if os.name == "posix" and (st.st_nlink != 1 or st.st_uid != os.getuid()):
                raise ValueError("The data directory contains an unsafe database file.")
    return directory


def project_id(value):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", value):
        raise argparse.ArgumentTypeError("Use a lowercase project ID.")
    return value


def main():
    parser = argparse.ArgumentParser(description="Rebbeca CLI")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--models-dir", default=None)
    parser.add_argument("--workspace-dir", default=None)
    parser.add_argument("--backups-dir", default=None)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--config", default=None)
    parser.add_argument("--lang", choices=("en", "es"), default=None)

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

    # Universal portability & lifecycle subcommands
    commands.add_parser("hardware")
    prof_cmd = commands.add_parser("profile")
    prof_cmd.add_argument("--override", default=None)
    commands.add_parser("local-llm")
    lc_cmd = commands.add_parser("lifecycle")
    lc_cmd.add_argument("--target", default="user_foreground")
    prot_cmd = commands.add_parser("protect")
    prot_cmd.add_argument("--workload", action="append", default=[])
    prot_cmd.add_argument("--active", action="append", default=[])
    up_cmd = commands.add_parser("upgrade-snapshot")
    up_cmd.add_argument("--version", default="0.7.0")
    ver_cmd = commands.add_parser("verify-snapshot")
    ver_cmd.add_argument("snapshot_dir", type=Path)
    rb_cmd = commands.add_parser("rollback-snapshot")
    rb_cmd.add_argument("snapshot_dir", type=Path)
    int_cmd = commands.add_parser("integrations")
    int_cmd.add_argument("--enable", action="append", default=[])
    commands.add_parser("doctor")

    idx_cmd = commands.add_parser("index-code")
    idx_cmd.add_argument("target_dir", type=Path)
    idx_cmd.add_argument("--query", nargs="*", default=[])
    commands.add_parser("cache-stats")
    tp_cmd = commands.add_parser("team-profiles")
    tp_cmd.add_argument("--category", default="coding")

    args = parser.parse_args()
    if os.name == "posix" and hasattr(os, "umask"):
        os.umask(0o077)
    try:
        layout = resolve_storage_layout(
            data_dir=args.data_dir,
            models_dir=args.models_dir,
            workspace_dir=args.workspace_dir,
            backups_dir=args.backups_dir,
            cache_dir=args.cache_dir,
            config_file=args.config,
            language=args.lang,
        )
        directory = data_root(layout.data_dir)
        if args.command == "rollback-snapshot":
            result = rollback_upgrade_snapshot(args.snapshot_dir, layout)
            print(json.dumps(result, sort_keys=True, ensure_ascii=False))
            return
        with closing(CognitiveCore(directory / "state.sqlite3")) as core:
            init_queue(core)
            if args.command == "health":
                result = {"status": core.db.execute("PRAGMA quick_check").fetchone()[0], "mode": "local", "layout": layout.to_dict()}
            elif args.command == "register":
                workspace = layout.workspace_dir / args.project if args.workspace_dir else (directory / "projects" / args.project)
                if workspace.resolve() != workspace:
                    raise ValueError("Project paths must not contain symbolic links.")
                workspace.mkdir(mode=(0o700 if os.name == "posix" else 0o755), parents=True, exist_ok=True)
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
            elif args.command == "integrations":
                result = build_optional_integrations_registry(args.enable).snapshot()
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
            elif args.command == "hardware":
                result = detect_hardware(directory)
            elif args.command == "profile":
                result = select_resource_profile(detect_hardware(directory), override=args.override)
            elif args.command == "local-llm":
                hw = detect_hardware(directory)
                prof = select_resource_profile(hw)
                eng = detect_inference_engines(hw)
                result = {"engines": eng, "recommendation": recommend_local_model(prof, eng)}
            elif args.command == "lifecycle":
                result = {
                    "managers": detect_service_managers(),
                    "generated_spec": generate_service_spec(args.target, layout),
                }
            elif args.command == "protect":
                hw = detect_hardware(directory)
                pol = ProtectedWorkloadPolicy(protected_names=tuple(args.workload))
                result = evaluate_resource_admission(hw, pol, active_workloads=args.active)
            elif args.command == "upgrade-snapshot":
                result = create_upgrade_snapshot(layout, args.version)
            elif args.command == "verify-snapshot":
                result = verify_upgrade_snapshot(args.snapshot_dir)
            elif args.command == "doctor":
                hw = detect_hardware(directory)
                prof = select_resource_profile(hw)
                eng = detect_inference_engines(hw)
                result = {
                    "db_status": core.db.execute("PRAGMA quick_check").fetchone()[0],
                    "layout": layout.to_dict(),
                    "hardware": hw,
                    "profile": prof,
                    "local_llm": recommend_local_model(prof, eng),
                    "service_managers": detect_service_managers(),
                    "integrations": build_optional_integrations_registry().snapshot(),
                }
            elif args.command == "index-code":
                tdir = args.target_dir.resolve()
                if not tdir.is_dir():
                    raise ValueError("Target directory must exist.")
                with closing(IncrementalSymbolIndex(layout.cache_dir / "code_index.sqlite3")) as idx:
                    result = idx.update_directory(tdir)
                    if args.query:
                        result["focused_context"] = idx.extract_focused_context(tdir, args.query)
            elif args.command == "cache-stats":
                with closing(DeterministicResultCache(layout.cache_dir / "result_cache.sqlite3")) as cache:
                    result = cache.stats()
            elif args.command == "team-profiles":
                with closing(TeamProfileTracker(directory / "model_teams.sqlite3")) as tracker:
                    result = {
                        "archetypes": list(CANDIDATE_TEAM_ARCHETYPES),
                        "ranking": tracker.rank_teams(args.category),
                    }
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
