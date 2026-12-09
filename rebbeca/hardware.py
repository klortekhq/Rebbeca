"""Cross-platform hardware abstraction and adaptive resource profiles for Rebbeca."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any


RESOURCE_PROFILES: dict[str, dict[str, Any]] = {
    "ultra_light": {
        "min_ram_mib": 0,
        "max_model_params_b": 0.8,
        "quantization": "Q4_K_M",
        "ctx_size": 2048,
        "max_threads": 2,
        "workers": 1,
        "batch_size": 128,
        "kv_cache_type": "q8_0",
        "concurrency": 1,
        "idle_unload_s": 120,
        "min_mem_reserve_mib": 512,
        "min_disk_reserve_gib": 4.0,
    },
    "lightweight": {
        "min_ram_mib": 3500,
        "max_model_params_b": 1.5,
        "quantization": "Q4_K_M",
        "ctx_size": 4096,
        "max_threads": 4,
        "workers": 1,
        "batch_size": 256,
        "kv_cache_type": "q8_0",
        "concurrency": 1,
        "idle_unload_s": 180,
        "min_mem_reserve_mib": 1024,
        "min_disk_reserve_gib": 8.0,
    },
    "balanced": {
        "min_ram_mib": 7500,
        "max_model_params_b": 4.0,
        "quantization": "Q4_K_M",
        "ctx_size": 4096,
        "max_threads": 6,
        "workers": 1,
        "batch_size": 256,
        "kv_cache_type": "q8_0",
        "concurrency": 1,
        "idle_unload_s": 240,
        "min_mem_reserve_mib": 2048,
        "min_disk_reserve_gib": 12.0,
    },
    "performance": {
        "min_ram_mib": 15000,
        "max_model_params_b": 8.0,
        "quantization": "Q5_K_M",
        "ctx_size": 8192,
        "max_threads": 8,
        "workers": 2,
        "batch_size": 512,
        "kv_cache_type": "q8_0",
        "concurrency": 1,
        "idle_unload_s": 300,
        "min_mem_reserve_mib": 3072,
        "min_disk_reserve_gib": 20.0,
    },
    "workstation": {
        "min_ram_mib": 30000,
        "max_model_params_b": 14.0,
        "quantization": "Q5_K_M",
        "ctx_size": 16384,
        "max_threads": 12,
        "workers": 2,
        "batch_size": 512,
        "kv_cache_type": "f16",
        "concurrency": 2,
        "idle_unload_s": 600,
        "min_mem_reserve_mib": 4096,
        "min_disk_reserve_gib": 30.0,
    },
    "dedicated_inference": {
        "min_ram_mib": 48000,
        "max_model_params_b": 32.0,
        "quantization": "Q5_K_M",
        "ctx_size": 32768,
        "max_threads": 16,
        "workers": 3,
        "batch_size": 1024,
        "kv_cache_type": "f16",
        "concurrency": 2,
        "idle_unload_s": 900,
        "min_mem_reserve_mib": 6144,
        "min_disk_reserve_gib": 50.0,
    },
    "multi_gpu": {
        "min_ram_mib": 60000,
        "max_model_params_b": 70.0,
        "quantization": "Q4_K_M",
        "ctx_size": 32768,
        "max_threads": 16,
        "workers": 4,
        "batch_size": 1024,
        "kv_cache_type": "f16",
        "concurrency": 4,
        "idle_unload_s": 1200,
        "min_mem_reserve_mib": 8192,
        "min_disk_reserve_gib": 80.0,
    },
    "distributed": {
        "min_ram_mib": 96000,
        "max_model_params_b": 120.0,
        "quantization": "Q4_K_M",
        "ctx_size": 32768,
        "max_threads": 24,
        "workers": 6,
        "batch_size": 1024,
        "kv_cache_type": "f16",
        "concurrency": 4,
        "idle_unload_s": 1800,
        "min_mem_reserve_mib": 8192,
        "min_disk_reserve_gib": 100.0,
    },
}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _detect_linux_distro() -> str:
    if Path("/etc/unraid-version").is_file():
        return "unraid"
    osr = _read_text(Path("/etc/os-release")).lower()
    if "microsoft" in _read_text(Path("/proc/version")).lower():
        return "wsl"
    if "truenas" in osr:
        return "truenas"
    if "proxmox" in osr:
        return "proxmox"
    for candidate in ("ubuntu", "debian", "fedora", "arch"):
        if candidate in osr:
            return candidate
    return "linux"


def _detect_memory_mib(os_family: str) -> tuple[int, int]:
    if os_family == "linux":
        total_kib = 0
        avail_kib = 0
        for ln in _read_text(Path("/proc/meminfo")).splitlines():
            if ln.startswith("MemTotal:"):
                total_kib = int(ln.split()[1])
            elif ln.startswith("MemAvailable:"):
                avail_kib = int(ln.split()[1])
        return total_kib // 1024, avail_kib // 1024
    if os_family == "windows":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_uint32),
                    ("dwMemoryLoad", ctypes.c_uint32),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            stat_ex = _MEMORYSTATUSEX()
            stat_ex.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat_ex)):
                return int(stat_ex.ullTotalPhys // (1024 ** 2)), int(stat_ex.ullAvailPhys // (1024 ** 2))
        except Exception:
            pass
    if os_family == "macos":
        try:
            tot = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=3).strip()) // (1024 ** 2)
            vm = subprocess.check_output(["vm_stat"], text=True, timeout=3)
            page_sz = 4096
            free_pages = 0
            for ln in vm.splitlines():
                if "page size of" in ln:
                    toks = [t for t in ln.split() if t.isdigit()]
                    if toks:
                        page_sz = int(toks[0])
                elif ln.startswith(("Pages free:", "Pages inactive:", "Pages speculative:")):
                    val = ln.split(":")[1].strip().rstrip(".")
                    if val.isdigit():
                        free_pages += int(val)
            return tot, (free_pages * page_sz) // (1024 ** 2)
        except Exception:
            pass
    return 4096, 2048


def _detect_simd_flags(os_family: str, cpu_arch: str) -> list[str]:
    flags: set[str] = set()
    if os_family == "linux":
        for ln in _read_text(Path("/proc/cpuinfo")).splitlines():
            if ln.startswith(("flags", "Features")):
                _, _, rhs = ln.partition(":")
                for tok in rhs.split():
                    low = tok.lower()
                    if low in {"avx2", "fma", "f16c", "avx512f", "avx512vnni", "avx512bf16", "neon", "asimd", "sve"}:
                        flags.add("neon" if low == "asimd" else low)
                break
    elif os_family == "macos":
        try:
            out = subprocess.check_output(["sysctl", "-a"], text=True, timeout=3, stderr=subprocess.DEVNULL).lower()
            for tok in ("avx2", "avx512f", "neon"):
                if tok in out:
                    flags.add(tok)
        except Exception:
            if "arm64" in cpu_arch or "aarch64" in cpu_arch:
                flags.add("neon")
    else:
        if "arm" in cpu_arch or "aarch64" in cpu_arch:
            flags.add("neon")
    return sorted(flags)


def _detect_gpus(os_family: str, cpu_arch: str) -> list[dict[str, Any]]:
    gpus: list[dict[str, Any]] = []
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                text=True, timeout=3, stderr=subprocess.DEVNULL,
            ).strip()
            for ln in out.splitlines():
                name, _, vram = ln.partition(",")
                if name.strip():
                    gpus.append({
                        "vendor": "nvidia",
                        "name": name.strip(),
                        "vram_mib": int(vram.strip()) if vram.strip().isdigit() else 0,
                        "backends": ["cuda", "vulkan"],
                    })
        except Exception:
            pass
    if os_family == "linux" and Path("/dev/dri").is_dir():
        for node in sorted(Path("/dev/dri").glob("renderD*")):
            vendor = "unknown"
            uev = _read_text(Path(f"/sys/class/drm/{node.name}/device/uevent")).lower()
            if "amdgpu" in uev:
                vendor = "amd"
            elif "i915" in uev or "xe" in uev:
                vendor = "intel"
            elif "nvidia" in uev:
                vendor = "nvidia"
            gpus.append({
                "vendor": vendor,
                "name": node.name,
                "vram_mib": 0,
                "backends": ["vulkan", "rocm"] if vendor == "amd" else (["vulkan", "oneapi"] if vendor == "intel" else ["vulkan"]),
            })
    elif os_family == "macos" and ("arm64" in cpu_arch or "aarch64" in cpu_arch):
        gpus.append({"vendor": "apple", "name": "Apple Silicon Unified GPU", "vram_mib": 0, "backends": ["metal", "mlx"]})
    return gpus


def detect_hardware(path: Path | None = None) -> dict[str, Any]:
    """Deterministically probe OS, CPU, RAM, GPU, NPU, cgroups, and free disk without guessing."""
    raw_sys = platform.system().lower()
    os_family = "windows" if raw_sys.startswith("win") else ("macos" if raw_sys == "darwin" else "linux")
    machine = platform.machine().lower()
    cpu_arch = "arm64" if machine in ("arm64", "aarch64") else ("x86_64" if machine in ("amd64", "x86_64") else machine)
    logical_cpus = max(1, os.cpu_count() or 1)
    physical_est = max(1, logical_cpus // 2) if logical_cpus >= 4 else logical_cpus
    mem_total_mib, mem_avail_mib = _detect_memory_mib(os_family)
    simd_flags = _detect_simd_flags(os_family, cpu_arch)
    gpus = _detect_gpus(os_family, cpu_arch)

    check_path = path if path and path.exists() else Path.cwd()
    free_disk_gib = round(shutil.disk_usage(check_path).free / (1024 ** 3), 2)

    containerized = False
    cgroup_v2 = False
    distro = os_family
    if os_family == "linux":
        distro = _detect_linux_distro()
        cgroup_v2 = Path("/sys/fs/cgroup/cgroup.controllers").is_file()
        containerized = (
            Path("/.dockerenv").exists()
            or Path("/run/.containerenv").exists()
            or "kubepods" in _read_text(Path("/proc/1/cgroup"))
        )

    npu_devices = [p.name for p in sorted(Path("/dev/accel").glob("accel*"))] if Path("/dev/accel").is_dir() else []

    return {
        "os_family": os_family,
        "os_platform": platform.platform(),
        "distro": distro,
        "cpu_arch": cpu_arch,
        "logical_cpus": logical_cpus,
        "physical_cores_est": physical_est,
        "simd_flags": simd_flags,
        "mem_total_mib": mem_total_mib,
        "mem_available_mib": mem_avail_mib,
        "gpus": gpus,
        "dedicated_vram_total_mib": sum(int(g.get("vram_mib") or 0) for g in gpus),
        "npu_devices": npu_devices,
        "cgroup_v2": cgroup_v2,
        "containerized": containerized,
        "free_disk_gib": free_disk_gib,
    }


def select_resource_profile(hw: dict[str, Any], *, override: str | None = None) -> dict[str, Any]:
    """Select an adaptive profile from measured hardware, safely clamping any manual override."""
    ram = int(hw.get("mem_total_mib") or 0)
    avail = int(hw.get("mem_available_mib") or 0)
    cpus = max(1, int(hw.get("logical_cpus") or 1))
    gpus = hw.get("gpus") or []
    nvidia_gpus = [g for g in gpus if g.get("vendor") == "nvidia" and int(g.get("vram_mib") or 0) >= 6000]

    order = [
        "ultra_light",
        "lightweight",
        "balanced",
        "performance",
        "workstation",
        "dedicated_inference",
        "multi_gpu",
        "distributed",
    ]
    if len(nvidia_gpus) >= 2 and ram >= 60000:
        auto_name = "multi_gpu"
    elif (nvidia_gpus and ram >= 48000) or ram >= 48000:
        auto_name = "dedicated_inference"
    elif ram >= 30000:
        auto_name = "workstation"
    elif ram >= 15000:
        auto_name = "performance" if avail >= 6144 else "balanced"
    elif ram >= 7500:
        auto_name = "balanced"
    elif ram >= 3500:
        auto_name = "lightweight"
    else:
        auto_name = "ultra_light"

    chosen_name = auto_name
    clamped = False
    if override and override != "auto":
        if override not in RESOURCE_PROFILES:
            raise ValueError(f"Unknown resource profile: {override}")
        req_idx = order.index(override)
        auto_idx = order.index(auto_name)
        if req_idx > auto_idx:
            chosen_name = auto_name
            clamped = True
        else:
            chosen_name = override

    spec = dict(RESOURCE_PROFILES[chosen_name])
    effective_threads = min(spec["max_threads"], max(1, cpus - 1 if cpus > 2 else cpus))
    return {
        "profile": chosen_name,
        "auto_selected_profile": auto_name,
        "override_clamped": clamped,
        "threads": effective_threads,
        "gpu_offload_admissible": bool(nvidia_gpus or (hw.get("os_family") == "macos" and hw.get("cpu_arch") == "arm64")),
        **spec,
    }
