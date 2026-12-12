# Compatibility & Support Matrix

Rebbeca distinguishes strictly between **Officially Verified**, **CI-Verified**, **Experimental / Community**, and **Unsupported / Unverified** targets. Hardware acceleration backends are never marked verified on compilation alone.

## Operating Systems & Environments

| Target | Architecture | Status | Lifecycle Adapter | Notes |
| --- | --- | --- | --- | --- |
| Linux (Ubuntu) | x86_64 | CI-Verified | `systemd_user` / `user_foreground` | Core tests on `ubuntu-latest` with Python 3.11 and 3.12 |
| Linux (Debian / Fedora / Arch) | x86_64 | Unverified distributions | `systemd_user` / `user_foreground` | Distribution-specific installation and service checks pending |
| Unraid | x86_64 | Officially Verified | `unraid_boot` / `user_foreground` | Verified on live AMD Ryzen / Linux cgroup v2 host |
| Docker | linux/amd64 | CI-Verified | `docker_compose` | CI builds the image and runs health and hardware checks with all capabilities dropped |
| Podman | linux/amd64 | Unverified runtime | `podman_compose` | Runtime and lifecycle checks pending |
| Windows 10/11 & Server | x86_64 | Pending CI qualification | `windows_task_scheduler` | Browser-based CLI sign-in requires a POSIX terminal |
| macOS (Intel & Apple Silicon) | x86_64 / arm64 | Pending CI qualification | `macos_launchd` | Architecture-specific qualification requires test receipts from the matching runner |
| Windows Subsystem for Linux (WSL2) | x86_64 / arm64 | Supported (POSIX) | `user_foreground` / `systemd_user` | Uses Linux POSIX + cgroup/proc paths where exposed |
| Linux ARM64 / Raspberry Pi | arm64 | Experimental | `systemd_user` / Docker | Adaptive `ultra_light` / `lightweight` profile selected automatically |
| Windows ARM64 | arm64 | Experimental | `windows_task_scheduler` | Core Python stdlib supported; native LLM binary availability varies |
| TrueNAS SCALE / Proxmox VMs | x86_64 | Community Supported | `systemd_user` / Docker | Linux cgroup v2 and container adapters apply cleanly |
| Kubernetes | x86_64 / arm64 | Optional Advanced | Container entrypoint | Deployable via non-privileged Pod specs; no host Docker socket |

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

- **CPU baseline (`AVX2` / `AVX-512` / `VNNI` / `NEON`):** Default portable path (`llama.cpp` verified on Zen 4 `AVX-512` Linux x86-64).
- **GPU & NPU (`CUDA`, `ROCm/HIP`, `Vulkan`, `Metal`, `oneAPI`, NPU):** Probed dynamically and listed only as hardware candidates until a local benchmark receipt verifies stability and speedup over CPU execution.
