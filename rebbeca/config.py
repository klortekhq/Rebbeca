"""Portable storage layout and versioned configuration schema for Rebbeca."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import sys
from typing import Any

CONFIG_SCHEMA_VERSION = 2

VALID_LANGUAGES = ("en", "es")


def default_base_dir() -> Path:
    """Return the platform-native application data directory for the current OS."""
    plat = sys.platform
    if os.name == "nt" or plat.startswith("win"):
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if root:
            return Path(root).expanduser().absolute() / "Rebbeca"
        return Path.home().expanduser().absolute() / "AppData" / "Local" / "Rebbeca"
    if plat == "darwin":
        return Path.home().expanduser().absolute() / "Library" / "Application Support" / "Rebbeca"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser().absolute() if xdg else (Path.home().expanduser().absolute() / ".local" / "share")
    return base / "rebbeca"


def _resolve_dir(raw: str | Path | None, fallback: Path) -> Path:
    target = Path(raw).expanduser().absolute() if raw else fallback.expanduser().absolute()
    if target.is_symlink():
        raise ValueError(f"Refusing symlink storage location: {target}")
    return target


@dataclass(frozen=True)
class StorageLayout:
    """Resolved per-deployment filesystem directories and configuration pointer."""

    data_dir: Path
    models_dir: Path
    workspace_dir: Path
    backups_dir: Path
    cache_dir: Path
    config_file: Path
    language: str = "en"

    def ensure_directories(self) -> None:
        mode = 0o700 if os.name == "posix" else 0o755
        for p in (self.data_dir, self.models_dir, self.workspace_dir, self.backups_dir, self.cache_dir):
            if p.is_symlink():
                raise ValueError(f"Refusing symlink directory: {p}")
            p.mkdir(parents=True, exist_ok=True)
            if os.name == "posix":
                try:
                    os.chmod(p, mode)
                except OSError:
                    pass

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: str(v) if isinstance(v, Path) else v for k, v in d.items()}


def migrate_config(raw: dict[str, Any]) -> dict[str, Any]:
    """Migrate configuration dictionaries deterministically to CONFIG_SCHEMA_VERSION."""
    if not isinstance(raw, dict):
        raise ValueError("Configuration root must be a JSON object.")
    out = dict(raw)
    ver = int(out.get("schema_version") or 1)
    if ver < 2:
        paths = dict(out.get("paths") or {})
        for key in ("data_dir", "models_dir", "workspace_dir", "backups_dir", "cache_dir"):
            if key in out and key not in paths:
                paths[key] = out[key]
        out["paths"] = paths
        out.setdefault("resource_profile", "auto")
        out.setdefault("local_inference", {"alias": "local-default", "offline_only": True})
        out.setdefault("protected_workloads", [])
        out.setdefault("integrations", {})
    lang = str(out.get("language") or "en").lower()
    out["language"] = lang if lang in VALID_LANGUAGES else "en"
    out["schema_version"] = CONFIG_SCHEMA_VERSION
    return out


def load_config(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"Refusing symlink config file: {path}")
    if not path.is_file():
        return migrate_config({})
    raw = json.loads(path.read_text(encoding="utf-8"))
    return migrate_config(raw)


def save_config(path: Path, data: dict[str, Any]) -> Path:
    if path.is_symlink():
        raise ValueError(f"Refusing symlink config path: {path}")
    migrated = migrate_config(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(migrated, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    if os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path


def resolve_storage_layout(
    *,
    data_dir: str | Path | None = None,
    models_dir: str | Path | None = None,
    workspace_dir: str | Path | None = None,
    backups_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
    config_file: str | Path | None = None,
    language: str | None = None,
) -> StorageLayout:
    """Resolve storage layout using precedence: explicit args > env vars > config file > platform defaults."""
    base = default_base_dir()
    cfg_raw = config_file or os.environ.get("REBBECA_CONFIG_FILE")
    resolved_data_pre = _resolve_dir(data_dir or os.environ.get("REBBECA_DATA_DIR"), base)
    cfg_path = _resolve_dir(cfg_raw, resolved_data_pre / "settings.json")
    cfg = load_config(cfg_path)
    cfg_paths = cfg.get("paths") or {}

    final_data = _resolve_dir(data_dir or os.environ.get("REBBECA_DATA_DIR") or cfg_paths.get("data_dir"), base)
    final_models = _resolve_dir(models_dir or os.environ.get("REBBECA_MODELS_DIR") or cfg_paths.get("models_dir"), final_data / "models")
    final_ws = _resolve_dir(workspace_dir or os.environ.get("REBBECA_WORKSPACE_DIR") or cfg_paths.get("workspace_dir"), final_data / "projects")
    final_bak = _resolve_dir(backups_dir or os.environ.get("REBBECA_BACKUPS_DIR") or cfg_paths.get("backups_dir"), final_data / "backups")
    final_cache = _resolve_dir(cache_dir or os.environ.get("REBBECA_CACHE_DIR") or cfg_paths.get("cache_dir"), final_data / "cache")

    lang = str(language or os.environ.get("REBBECA_LANG") or cfg.get("language") or "en").lower()
    if lang not in VALID_LANGUAGES:
        lang = "en"

    return StorageLayout(
        data_dir=final_data,
        models_dir=final_models,
        workspace_dir=final_ws,
        backups_dir=final_bak,
        cache_dir=final_cache,
        config_file=cfg_path,
        language=lang,
    )
