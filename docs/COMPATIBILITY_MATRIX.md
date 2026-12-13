# Compatibility & Support Matrix

Rebbeca distinguishes strictly between **Officially Verified**, **CI-Verified**, **Experimental / Community**, and **Unsupported / Unverified** targets. Hardware acceleration backends are never marked verified on compilation alone.

## Operating Systems & Environments

| Target | Architecture | Status | Lifecycle Adapter | Notes |
| --- | --- | --- | --- | --- |
| Linux (Ubuntu) | x86_64 | CI-Verified | `systemd_user` / `user_foreground` | Core tests on `ubuntu-latest` with Python 3.11 and 3.12 |
| Linux (Ubuntu 24.04) | arm64 | CI-Verified | `systemd_user` / `user_foreground` | Core tests on `ubuntu-24.04-arm` with Python 3.11 and 3.12 |
| Linux (Debian / Fedora / Arch) | x86_64 | Unverified distributions | `systemd_user` / `user_foreground` | Distribution-specific installation and service checks pending |
| Unraid | x86_64 | Officially Verified | `unraid_boot` / `user_foreground` | Verified on live AMD Ryzen / Linux cgroup v2 host |
| Docker | linux/amd64 | CI-Verified | `docker_compose` | CI builds the image and runs health and hardware checks with all capabilities dropped |
| Podman | linux/amd64 | Unverified runtime | `podman_compose` | Runtime and lifecycle checks pending |
| Windows (GitHub-hosted runner) | x86_64 | CI-Verified | `windows_task_scheduler` | Core tests on `windows-latest` with Python 3.11 and 3.12. Browser-based CLI sign-in requires a POSIX terminal |
| macOS 15 (Intel) | x86_64 | CI-Verified | `macos_launchd` | Core tests on `macos-15-intel` with Python 3.11 and 3.12 |
| macOS 15 (Apple Silicon) | arm64 | CI-Verified | `macos_launchd` | Core tests on `macos-15` with Python 3.11 and 3.12 |
| Windows Subsystem for Linux (WSL2) | x86_64 / arm64 | Supported (POSIX) | `user_foreground` / `systemd_user` | Uses Linux POSIX + cgroup/proc paths where exposed |
| Raspberry Pi | arm64 | Experimental | `systemd_user` / Docker | Device-specific installation and inference checks pending |
| Windows 11 (GitHub-hosted runner) | arm64 | CI-Verified | `windows_task_scheduler` | Core tests on `windows-11-arm` with native Python 3.11 and 3.12 |
| TrueNAS SCALE / Proxmox VMs | x86_64 | Community Supported | `systemd_user` / Docker | Linux cgroup v2 and container adapters apply cleanly |
| Kubernetes | x86_64 / arm64 | Optional Advanced | Container entrypoint | Deployable via non-privileged Pod specs; no host Docker socket |

CI-Verified operating system rows cover the tests, quickstart and installer dry run on the listed runner. Service lifecycle and real model inference require their own platform receipts. See the [architecture matrix run](https://github.com/klortekhq/Rebbeca/actions/runs/49087505422) for runner and Python architecture checks.

## Adaptive Resource Profiles

| Profile | Min RAM | Max Local Model | Default Context | Quantization | Min RAM Reserve |
| --- | --- | --- | --- | --- | --- |
| `ultra_light` | < 3.5 GiB | 0.8B | 2,048 | `Q4_K_M` | 512 MiB |
| `lightweight` | 3.5 GiB | 1.5B | 4,096 | `Q4_K_M` | 1,024 MiB |
| `balanced` | 7.5 GiB | 4.0B | 4,096 | `Q4_K_M` | 2,048 MiB |
| `performance` | 15.0 GiB | 8.0B | 8,192 | `Q5_K_M` | 3,072 MiB |
| `workstation` | 30.0 GiB | 14.0B | 16,384 | `Q5_K_M` | 4,096 MiB |
| `dedicated_inference` | 48.0 GiB | 32.0B | 32,768 | `Q5_K_M` | 6,144 MiB |
| `multi_gpu` | 60.0 GiB | 70.0B | 32,768 | `Q4_K_M` | 8,192 MiB |
| `distributed` | 96.0 GiB | 120.0B | 32,768 | `Q4_K_M` | 8,192 MiB |

## Inference Engine & Hardware Acceleration Matrix

Rebbeca classifies **native inference kernels** (`llama.cpp`, `ik_llama.cpp`, `mistral.rs`, `Candle`, `MLX`, `ONNX Runtime GenAI`, `OpenVINO`, `TensorRT-LLM`, `bitnet.cpp`, `llamafile`) separately from **serving frameworks** (`Ollama`, `LocalAI`, `vLLM`, `SGLang`).

On Ubuntu 24.04 ARM64 and macOS 15 (Intel and Apple Silicon), a fresh installation with Python 3.12 verified SQLite integrity and generated a short response via the installed offline adapter. This [CPU inference check](https://github.com/klortekhq/Rebbeca/actions/runs/49087146456) used llama.cpp b11680 and Qwen2.5-0.5B-Instruct Q4_K_M. The logs record arithmetic results separately from inference connectivity.

The [Windows 11 ARM64 CPU inference check](https://github.com/klortekhq/Rebbeca/actions/runs/49087505420/job/150996303548) used native Python 3.12.10 and verified the ARM64 executable header and archive checksum before running the same engine and model. The installed offline adapter generated a short response and the database passed SQLite integrity checks.

- **CPU baseline (`AVX2` / `AVX-512` / `VNNI` / `NEON`):** Default portable path (`llama.cpp` verified on Zen 4 `AVX-512` Linux x86-64).
- **GPU & NPU (`CUDA`, `ROCm/HIP`, `Vulkan`, `Metal`, `oneAPI`, NPU):** Probed dynamically and listed only as hardware candidates until a local benchmark receipt verifies stability and speedup over CPU execution.
