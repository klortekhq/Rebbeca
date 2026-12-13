"""Backend-neutral local inference discovery, model catalog & offline loopback adapter."""
from __future__ import annotations

import hashlib
import ipaddress
import json
from pathlib import Path
import shutil
from typing import Any
from urllib.parse import urlsplit
import urllib.request


LOCAL_DEFAULT_ALIAS = "local-default"

INFERENCE_ENGINES: dict[str, dict[str, Any]] = {
    "llama.cpp": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "avx2", "avx512", "neon", "cuda", "vulkan", "rocm", "metal"], "binaries": ["llama-server", "llama-cli"]},
    "ik_llama.cpp": {"category": "native_kernel", "os": ["linux", "macos"], "backends": ["cpu", "avx2", "avx512", "neon"], "binaries": ["ik-llama-server", "llama-server"]},
    "mistral.rs": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "cuda", "metal"], "binaries": ["mistralrs-server"]},
    "candle": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "cuda", "metal"], "binaries": ["candle-server"]},
    "ollama": {"category": "serving_framework", "os": ["linux", "windows", "macos"], "backends": ["cpu", "cuda", "rocm", "metal"], "binaries": ["ollama"]},
    "localai": {"category": "serving_framework", "os": ["linux", "windows", "macos"], "backends": ["cpu", "cuda", "vulkan"], "binaries": ["local-ai"]},
    "mlx": {"category": "native_kernel", "os": ["macos"], "backends": ["metal", "mlx"], "binaries": ["mlx_lm.server"]},
    "onnxruntime-genai": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "cuda", "oneapi"], "binaries": ["ort-genai-server"]},
    "openvino": {"category": "native_kernel", "os": ["linux", "windows"], "backends": ["cpu", "oneapi"], "binaries": ["ovms"]},
    "vllm": {"category": "serving_framework", "os": ["linux"], "backends": ["cuda", "rocm", "cpu"], "binaries": ["vllm"]},
    "sglang": {"category": "serving_framework", "os": ["linux"], "backends": ["cuda"], "binaries": ["sglang"]},
    "tensorrt-llm": {"category": "native_kernel", "os": ["linux", "windows"], "backends": ["cuda"], "binaries": ["trtllm-serve"]},
    "bitnet.cpp": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "avx2", "avx512", "neon"], "binaries": ["bitnet-cli"]},
    "llamafile": {"category": "native_kernel", "os": ["linux", "windows", "macos"], "backends": ["cpu", "avx2", "avx512"], "binaries": ["llamafile"]},
}

UNIVERSAL_MODEL_CATALOGUE: list[dict[str, Any]] = [
    {"id": "qwen2.5-0.5b-instruct-q4km", "params_b": 0.5, "role": "lightweight_fallback", "quantization": "Q4_K_M", "min_ram_mib": 1200, "license": "Apache-2.0", "min_profile": "ultra_light"},
    {"id": "qwen3.5-0.8b-q4km", "params_b": 0.8, "role": "general", "quantization": "Q4_K_M", "min_ram_mib": 1800, "license": "Apache-2.0", "min_profile": "ultra_light"},
    {"id": "lfm2.5-1.2b-instruct-q4km", "params_b": 1.2, "role": "general", "quantization": "Q4_K_M", "min_ram_mib": 2400, "license": "LFM-1.0", "min_profile": "lightweight"},
    {"id": "qwen2.5-coder-1.5b-instruct-q4km", "params_b": 1.5, "role": "coding", "quantization": "Q4_K_M", "min_ram_mib": 2800, "license": "Apache-2.0", "min_profile": "lightweight"},
    {"id": "qwen3.5-2b-q4km", "params_b": 2.0, "role": "general", "quantization": "Q4_K_M", "min_ram_mib": 4096, "license": "Apache-2.0", "min_profile": "balanced"},
    {"id": "qwen3.5-4b-q4km", "params_b": 4.0, "role": "coding_reasoning", "quantization": "Q4_K_M", "min_ram_mib": 7200, "license": "Apache-2.0", "min_profile": "balanced"},
    {"id": "qwen3-embedding-0.6b-q8", "params_b": 0.6, "role": "embedding", "quantization": "Q8_0", "min_ram_mib": 1400, "license": "Apache-2.0", "min_profile": "ultra_light"},
    {"id": "qwen2.5-coder-7b-q5km", "params_b": 7.0, "role": "coding", "quantization": "Q5_K_M", "min_ram_mib": 12000, "license": "Apache-2.0", "min_profile": "performance"},
    {"id": "qwen2.5-coder-14b-q5km", "params_b": 14.0, "role": "coding_reasoning", "quantization": "Q5_K_M", "min_ram_mib": 22000, "license": "Apache-2.0", "min_profile": "workstation"},
]


def detect_inference_engines(hw: dict[str, Any]) -> dict[str, Any]:
    """Detect installed local inference runtimes and rank compatible candidates for the host hardware."""
    os_family = str(hw.get("os_family") or "linux")
    gpu_backends = {b for g in (hw.get("gpus") or []) for b in (g.get("backends") or [])}
    simd = set(hw.get("simd_flags") or [])

    engines: list[dict[str, Any]] = []
    for name, meta in INFERENCE_ENGINES.items():
        if os_family not in meta["os"]:
            continue
        found = next((shutil.which(b) for b in meta["binaries"] if shutil.which(b)), None)
        supported_accel = sorted((set(meta["backends"]) & ({"cpu"} | simd | gpu_backends)))
        engines.append({
            "engine": name,
            "category": meta["category"],
            "installed": bool(found),
            "binary_path": found,
            "acceleration": supported_accel or ["cpu"],
        })
    engines.sort(key=lambda e: (not e["installed"], e["category"] != "native_kernel", e["engine"]))
    preferred = next((e["engine"] for e in engines if e["installed"]), "llama.cpp")
    return {
        "alias": LOCAL_DEFAULT_ALIAS,
        "cpu_baseline_available": True,
        "preferred_engine": preferred,
        "engines": engines,
    }


def recommend_local_model(profile: dict[str, Any], engines: dict[str, Any] | None = None) -> dict[str, Any]:
    """Resolve `local-default` and lightweight fallback from profile capacity and model catalog."""
    max_b = float(profile.get("max_model_params_b") or 1.5)
    candidates = [m for m in UNIVERSAL_MODEL_CATALOGUE if m["role"] != "embedding" and m["params_b"] <= max_b]
    candidates.sort(key=lambda m: (m["params_b"], m["role"] == "coding"), reverse=True)
    default_model = candidates[0] if candidates else UNIVERSAL_MODEL_CATALOGUE[0]
    fallback = UNIVERSAL_MODEL_CATALOGUE[0]
    return {
        "alias": LOCAL_DEFAULT_ALIAS,
        "profile": profile.get("profile", "balanced"),
        "default_model": default_model,
        "lightweight_fallback": fallback,
        "recommended_engine": (engines or {}).get("preferred_engine", "llama.cpp"),
        "offline_capable": True,
    }


def verify_artifact_sha256(path: Path, expected_sha256: str) -> dict[str, Any]:
    """Verify local GGUF/model artifact integrity before loading."""
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Model artifact must be an existing regular file: {path}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual = h.hexdigest()
    expected = expected_sha256.strip().lower()
    if actual != expected:
        raise ValueError(f"Artifact SHA-256 mismatch: expected {expected}, got {actual}")
    return {"path": str(path), "sha256": actual, "verified": True, "bytes": path.stat().st_size}


def _is_loopback_host(host: str) -> bool:
    clean = host.strip().lower().strip("[]")
    if clean == "localhost":
        return True
    try:
        return ipaddress.ip_address(clean).is_loopback
    except ValueError:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalInferenceAdapter:
    """Backend-neutral OpenAI-compatible client enforcing offline loopback guarantees."""

    def __init__(
        self,
        *,
        endpoint: str = "http://127.0.0.1:18434",
        model_alias: str = LOCAL_DEFAULT_ALIAS,
        api_token: str = "",
        offline_mode: bool = True,
    ) -> None:
        parsed = urlsplit(endpoint)
        host = parsed.hostname or ""
        if offline_mode and (
            parsed.scheme not in {"http", "https"} or not _is_loopback_host(host)
            or parsed.username is not None or parsed.query or parsed.fragment
        ):
            raise ValueError("OFFLINE_EXTERNAL_SUBSTITUTION_FORBIDDEN")
        self.endpoint = endpoint.rstrip("/")
        self.model_alias = model_alias
        self.api_token = api_token
        self.offline_mode = offline_mode
        self._open = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect()).open
            if offline_mode else urllib.request.urlopen
        )

    def health(self, timeout: float = 3.0) -> dict[str, Any]:
        req = urllib.request.Request(f"{self.endpoint}/health", method="GET")
        if self.api_token:
            req.add_header("Authorization", f"Bearer {self.api_token}")
        with self._open(req, timeout=timeout) as resp:
            return {"status": resp.status, "body": resp.read(2048).decode("utf-8", errors="replace")}

    def complete(
        self, prompt: str, *, max_tokens: int = 256, timeout: float = 30.0,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        payload = json.dumps({
            "model": self.model_alias,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        req = urllib.request.Request(f"{self.endpoint}/v1/chat/completions", data=payload, headers=headers, method="POST")
        with self._open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
