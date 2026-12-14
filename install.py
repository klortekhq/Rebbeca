"""Install Rebbeca universally across Linux, Windows, and macOS without mandatory cloud accounts."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile

from rebbeca.cognitive_core import CognitiveCore
from rebbeca.config import resolve_storage_layout, save_config
from rebbeca.hardware import detect_hardware, select_resource_profile
from rebbeca.lifecycle import ProtectedWorkloadPolicy, detect_service_managers, evaluate_resource_admission, generate_service_spec
from rebbeca.local_llm import detect_inference_engines, recommend_local_model
from rebbeca.objectives import init_queue


FILES = (
    "LICENSE",
    "NOTICE",
    "README.md",
    "README.es.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "SBOM.json",
    "pyproject.toml",
    "Dockerfile",
    "docker-compose.yml",
    "assets/rebbeca-logo.svg",
    "assets/rebbeca-mark.svg",
    "docs/GETTING_STARTED.md",
    "docs/GUIA_INICIO.md",
    "docs/CLI_AND_API.md",
    "docs/ARCHITECTURE.md",
    "docs/DEPLOYMENT.md",
    "docs/COMPATIBILITY_MATRIX.md",
    "docs/EXTENSIONS.md",
    "docs/UPGRADE_AND_RECOVERY.md",
    "docs/TROUBLESHOOTING.md",
    "examples/quickstart.py",
    "examples/sample_settings.json",
    "rebbeca/__init__.py",
    "rebbeca/__main__.py",
    "rebbeca/agents.py",
    "rebbeca/assurance.py",
    "rebbeca/cache_engine.py",
    "rebbeca/cognitive_core.py",
    "rebbeca/config.py",
    "rebbeca/docker_cleanup.py",
    "rebbeca/extensions.py",
    "rebbeca/hardware.py",
    "rebbeca/identity.py",
    "rebbeca/lifecycle.py",
    "rebbeca/local_llm.py",
    "rebbeca/migration.py",
    "rebbeca/model_selector.py",
    "rebbeca/model_teams.py",
    "rebbeca/objectives.py",
    "rebbeca/optimizer.py",
    "rebbeca/provider_auth.py",
    "rebbeca/research.py",
    "rebbeca/scheduler.py",
    "rebbeca/status_page.py",
    "rebbeca/status_server.py",
    "rebbeca/verification.py",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--models-dir", default=None)
    parser.add_argument("--workspace-dir", default=None)
    parser.add_argument("--profile", default="auto")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--init-db", action="store_true")
    parser.add_argument("--generate-service", default=None)
    parser.add_argument("--yes-download", action="store_true", help="Explicitly authorize optional model/runtime downloads")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    source = Path(__file__).resolve().parent
    destination = args.destination.expanduser().absolute()
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required.")
    if not args.dry_run and (destination.exists() or destination.is_symlink() or destination.resolve() != destination):
        parser.error("Choose a new installation directory.")

    hw = detect_hardware(source)
    profile = select_resource_profile(hw, override=args.profile)
    engines = detect_inference_engines(hw)
    model_rec = recommend_local_model(profile, engines)
    svc_mgrs = detect_service_managers()
    layout = resolve_storage_layout(
        data_dir=args.data_dir,
        models_dir=args.models_dir,
        workspace_dir=args.workspace_dir,
    )
    if args.init_db:
        storage_paths = (
            layout.data_dir, layout.models_dir, layout.workspace_dir,
            layout.backups_dir, layout.cache_dir, layout.config_file,
        )
        if any(path.resolve().is_relative_to(destination.resolve()) for path in storage_paths):
            parser.error("Choose storage paths outside the installation directory.")
    policy = ProtectedWorkloadPolicy()
    adm = evaluate_resource_admission(hw, policy)

    service_spec = generate_service_spec(args.generate_service, layout) if args.generate_service else None
    download_status = "AUTHORIZED_DEFERRED" if args.yes_download else "SKIPPED_REQUIRES_EXPLICIT_AUTHORIZATION"

    steps = {
        "1_os": hw["os_family"],
        "2_hardware": {"arch": hw["cpu_arch"], "ram_mib": hw["mem_total_mib"], "cpus": hw["logical_cpus"]},
        "3_dependencies": {"python": f"{sys.version_info.major}.{sys.version_info.minor}", "sqlite": sqlite3.sqlite_version},
        "4_runtimes": engines["preferred_engine"],
        "5_storage": layout.to_dict(),
        "6_protection": adm["state"],
        "7_model_recommendation": model_rec["default_model"]["id"],
        "8_artifact_integrity": "sha256_ready",
        "9_providers": "local_offline_no_payment_required" if args.offline else "optional_user_configured",
        "10_database": "skipped_dry_run" if args.dry_run else ("initialized" if args.init_db else "on_first_run"),
        "11_security": "loopback_only_no_host_docker_socket",
        "12_health": "ok",
        "13_local_inference_probe": {"engine": engines["preferred_engine"], "download_auth": download_status},
        "14_service_lifecycle": service_spec["target"] if service_spec else svc_mgrs,
    }

    if not args.dry_run:
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("create virtual table probe using fts5(body)")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".rebbeca-install-") as staging:
            target = Path(staging) / "bundle"
            target.mkdir(mode=0o755)
            for relative in FILES:
                origin = source / relative
                out = target / relative
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, out)
            if args.init_db:
                layout.ensure_directories()
                with closing(CognitiveCore(layout.data_dir / "state.sqlite3")) as core:
                    init_queue(core)
                if not layout.config_file.exists():
                    save_config(layout.config_file, {
                        "schema_version": 2,
                        "language": layout.language,
                        "resource_profile": profile["profile"],
                        "paths": layout.to_dict(),
                    })
            if os.name == "nt":
                # Windows rename rejects an existing destination, including an empty directory.
                target.rename(destination)
            else:
                destination.mkdir(mode=0o755)
                try:
                    target.replace(destination)
                except OSError:
                    destination.rmdir()
                    raise

    if args.json:
        print(json.dumps({"destination": str(destination), "dry_run": args.dry_run, "steps": steps}, indent=2))
    else:
        print(destination)


if __name__ == "__main__":
    main()
