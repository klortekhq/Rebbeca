"""Safe ephemeral Docker test container guard and cleanup helper for Rebbeca."""
from __future__ import annotations

import json
import subprocess
import time
from typing import Any

EPHEMERAL_LABEL_KEY = "com.klortek.rebbeca.ephemeral"
EPHEMERAL_MANAGED_KEY = "com.klortek.rebbeca.managed"
EPHEMERAL_MANAGED_VAL = "rebbeca-test"
EPHEMERAL_NAME_PREFIXES: tuple[str, ...] = (
    "rebbeca-verify-",
    "rebbeca-codex-",
    "rebbeca-gemini-wt-",
    "rebbeca-test-",
    "rebbeca-sandbox-",
)
PROTECTED_LABEL_KEYS: tuple[str, ...] = (
    "net.unraid.docker.managed",
)


def parse_docker_labels(raw: dict[str, str] | str | None) -> dict[str, str]:
    """Normalize Docker labels from a dict or comma-separated `k=v` string."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        return {str(k).strip(): str(v).strip() for k, v in raw.items() if str(k).strip()}
    out: dict[str, str] = {}
    for part in str(raw).split(","):
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        if k:
            out[k] = v.strip()
    return out


def ephemeral_label_args(purpose: str = "test", run_id: str = "") -> list[str]:
    """Return `--label` flags marking a test container as Rebbeca-ephemeral."""
    safe_purpose = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in str(purpose or "test"))[:48] or "test"
    args = [
        "--label", f"{EPHEMERAL_LABEL_KEY}=true",
        "--label", f"{EPHEMERAL_MANAGED_KEY}={EPHEMERAL_MANAGED_VAL}",
        "--label", f"com.klortek.rebbeca.purpose={safe_purpose}",
        "--label", f"com.klortek.rebbeca.created_at={int(time.time())}",
    ]
    if run_id:
        safe_run = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in str(run_id))[:64]
        if safe_run:
            args.extend(["--label", f"com.klortek.rebbeca.run_id={safe_run}"])
    return args


def is_rebbeca_ephemeral_container(name: str, labels: dict[str, str] | str | None = None) -> bool:
    """Return True only for Rebbeca test containers, never user-managed containers."""
    lbl = parse_docker_labels(labels)
    if any(k in lbl for k in PROTECTED_LABEL_KEYS):
        return False
    cname = str(name or "").strip().lstrip("/")
    if lbl.get(EPHEMERAL_LABEL_KEY) == "true" and lbl.get(EPHEMERAL_MANAGED_KEY) == EPHEMERAL_MANAGED_VAL:
        return True
    return bool(cname and cname.startswith(EPHEMERAL_NAME_PREFIXES))


def is_rebbeca_ephemeral_image(ref: str, labels: dict[str, str] | str | None = None) -> bool:
    """Return True only for explicitly tagged Rebbeca test images."""
    lbl = parse_docker_labels(labels)
    if any(k in lbl for k in PROTECTED_LABEL_KEYS):
        return False
    if lbl.get(EPHEMERAL_LABEL_KEY) == "true" and lbl.get(EPHEMERAL_MANAGED_KEY) == EPHEMERAL_MANAGED_VAL:
        return True
    low = str(ref or "").strip().lower()
    return low.startswith("rebbeca-test") or low.startswith("klortek/rebbeca-test")


def cleanup_ephemeral_container(
    name: str,
    *,
    remove_images: list[str] | None = None,
) -> dict[str, Any]:
    """Safely remove an ephemeral Rebbeca test container (`docker rm -f -v`) without touching user containers."""
    cname = str(name or "").strip().lstrip("/")
    labels: dict[str, str] = {}
    if cname:
        try:
            ir = subprocess.run(["docker", "inspect", "--format", "{{json .Config.Labels}}", cname], capture_output=True, text=True, timeout=6)
            if ir.returncode == 0 and ir.stdout.strip():
                parsed = json.loads(ir.stdout.strip())
                if isinstance(parsed, dict):
                    labels = parse_docker_labels(parsed)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if not is_rebbeca_ephemeral_container(cname, labels):
        return {"ok": False, "skipped_protected": True, "container": cname, "removed_container": False, "removed_images": []}
    res = subprocess.run(["docker", "rm", "-f", "-v", cname], capture_output=True, text=True, timeout=12)
    rm_imgs: list[str] = []
    for img in remove_images or []:
        ref = str(img or "").strip()
        if ref and is_rebbeca_ephemeral_image(ref):
            if subprocess.run(["docker", "rmi", "-f", ref], capture_output=True, text=True, timeout=12).returncode == 0:
                rm_imgs.append(ref)
    return {"ok": res.returncode == 0, "skipped_protected": False, "container": cname, "removed_container": res.returncode == 0, "removed_images": rm_imgs}
