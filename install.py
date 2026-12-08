"""Install Rebbeca into a clean application directory without network access."""
import argparse
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


FILES = (
    "LICENSE",
    "NOTICE",
    "README.md",
    "README.es.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "pyproject.toml",
    "assets/rebbeca-logo.svg",
    "assets/rebbeca-mark.svg",
    "docs/GETTING_STARTED.md",
    "docs/GUIA_INICIO.md",
    "docs/CLI_AND_API.md",
    "docs/ARCHITECTURE.md",
    "docs/DEPLOYMENT.md",
    "docs/TROUBLESHOOTING.md",
    "examples/quickstart.py",
    "examples/sample_settings.json",
    "rebbeca/__init__.py",
    "rebbeca/__main__.py",
    "rebbeca/agents.py",
    "rebbeca/assurance.py",
    "rebbeca/cognitive_core.py",
    "rebbeca/docker_cleanup.py",
    "rebbeca/extensions.py",
    "rebbeca/identity.py",
    "rebbeca/migration.py",
    "rebbeca/model_selector.py",
    "rebbeca/objectives.py",
    "rebbeca/optimizer.py",
    "rebbeca/provider_auth.py",
    "rebbeca/research.py",
    "rebbeca/scheduler.py",
    "rebbeca/status_page.py",
    "rebbeca/verification.py",
    "rebbeca/status_server.py",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    destination = args.destination.absolute()
    if destination.exists() or destination.is_symlink() or destination.resolve() != destination:
        parser.error("Choose a new installation directory.")
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required.")
    with sqlite3.connect(":memory:") as db:
        try:
            db.execute("CREATE VIRTUAL TABLE preflight USING fts5(content)")
        except sqlite3.DatabaseError:
            parser.error("SQLite FTS5 is required.")
    if not destination.parent.is_dir():
        parser.error("The parent installation directory must exist.")
    with tempfile.TemporaryDirectory(prefix=".rebbeca-install-", dir=destination.parent) as temp:
        target = Path(temp) / "app"
        target.mkdir(mode=0o700)
        for rel in FILES:
            item = source / rel
            if item.resolve() != item or not item.is_file():
                parser.error(f"Required source file is unavailable: {rel}")
            copy = target / rel
            copy.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(item, copy)
        destination.mkdir(mode=0o700)
        try:
            target.replace(destination)
        except OSError:
            destination.rmdir()
            raise
    print(destination)


if __name__ == "__main__":
    main()
