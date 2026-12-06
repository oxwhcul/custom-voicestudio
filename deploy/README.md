# Custom Voice Studio — Models Docker Deployment

Option A (**runtimes baked in, weights persisted on volume**) Docker builds from [Dockerfile.models](Dockerfile.models):
- **In-process engines**: `omnivoice` (0.6B) + `faster-whisper` ASR (with cuDNN 8 compat on CUDA)
- **Native C++ engine**: `cosyvoice-gguf` (`Lourdle/cosyvoice.cpp` + Vulkan + `Microsoft.ML.OnnxRuntime`)
- **Pre-installed sidecar venvs** (in `/opt/voicestudio_engines`): `voxcpm2`, `indextts2`, `confucius4-tts`, and `ming-tts` (CUDA only)
- **Security & low-RAM defaults**: Non-root `USER 1000:1000`, loopback-only `127.0.0.1:3900` compose binding, low-RAM pre-spawn eviction + `malloc_trim(0)`, and model defaults wired to `dkXKwPKhQc50W/*` HF mirrors.

*(Weights download on first use into `./omnivoice_data/huggingface` so you can persist them across container upgrades.)*

---

## Platform & GPU Compatibility Matrix

| Platform | GPU Acceleration in Docker | Image / Build Variant | Notes |
| :--- | :--- | :--- | :--- |
| **NVIDIA + Linux** | **Full CUDA** + Vulkan | `ghcr.io/oxwhcul/custom-voicestudio:models` *(prebuilt)* | All 6 engines (`ming-tts` included) |
| **NVIDIA + Windows** | **Full CUDA** (WSL2) | `ghcr.io/oxwhcul/custom-voicestudio:models` *(prebuilt)* | Same `linux/amd64` CUDA image via Docker Desktop WSL2 |
| **AMD + Linux** | **ROCm** (PyTorch) + **Vulkan** (`cosyvoice-gguf`) | `GPU_FLAVOR=rocm` (`:models-rocm`) | `ming-tts` is skipped (NVIDIA CUDA only) |
| **AMD + Windows** | **CPU-only in Docker** | `GPU_FLAVOR=cpu` (`cpu-base`) | Docker Desktop WSL2 lacks consumer AMD ROCm GPU passthrough; for GPU/Vulkan on Windows, run native VoiceStudio ([windows-rocm.md](../docs/install/windows-rocm.md)) |
| **M-series Mac (Apple Silicon)** | **CPU-only in Docker** (`linux/arm64`) | `GPU_FLAVOR=cpu` (`:models-cpu-arm64`) | Docker Desktop on macOS runs in a Linux VM with no Metal/MPS passthrough; for native Apple Silicon MPS acceleration, run VoiceStudio natively ([macos.md](../docs/install/macos.md)) |

---

## Recommended System Resources

| Resource | Minimum | Recommended | Notes |
| :--- | :--- | :--- | :--- |
| **GPU / VRAM** | 6 GB NVIDIA CUDA or AMD ROCm | 6–8+ GB | `omnivoice` measured `~1.89 GiB` loaded / `~2.34 GiB` peak VRAM. Load **one engine at a time** on 6 GB VRAM. `ming-tts` requires NVIDIA CUDA. |
| **System RAM** | 8 GB (+ 8–12 GB swap/zram) | **16 GB+** | Measured CPU Peak RAM in CI: `omnivoice` **3,441 MiB**, `faster-whisper` (`large-v3`) **4,438 MiB**, `confucius4-tts` **8,616 MiB**, `indextts2` **10,853 MiB**, `voxcpm2` **11,282 MiB**. |
| **Disk Space** | 40 GB free | 50+ GB SSD | ~15–20 GB for the Docker image + ~20–30 GB for cached Hugging Face weights. |

> [!TIP]
> After starting the container, open **Settings → Performance & Device → Memory & VRAM Benchtest** (or run `docker exec custom-voicestudio python3 scripts/bench_memory.py`) to measure exact RAM and VRAM usage on your hardware.

---

## Prerequisites

If the `ghcr.io` package is **Private**, log in with a GitHub PAT (`read:packages` scope):
```bash
echo "<GITHUB_PAT>" | docker login ghcr.io -u <YOUR_GITHUB_USER> --password-stdin
```

---

## Build & Run by Platform

### 1. NVIDIA + Linux

Requires Docker Engine + [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) (`sudo nvidia-ctk runtime configure --runtime=docker`).

**Pull & run (or use `docker compose -f deploy/docker-compose.models.yml up -d`):**
```bash
docker pull ghcr.io/oxwhcul/custom-voicestudio:models
mkdir -p omnivoice_data
docker run -d --name custom-voicestudio \
  --gpus all --user 1000:1000 \
  -p 127.0.0.1:3900:3900 \
  -e OMNIVOICE_API_KEY="$(openssl rand -hex 32)" \
  -e OMNIVOICE_DEVICE=cuda \
  -v "$PWD/omnivoice_data:/app/omnivoice_data" \
  ghcr.io/oxwhcul/custom-voicestudio:models
```
*(To build locally: `docker build -f deploy/Dockerfile.models -t custom-voicestudio:models .`)*

---

### 2. NVIDIA + Windows (Docker Desktop + WSL2)

Requires **Windows 10/11** with **Docker Desktop (WSL2 backend)** and a current **Windows NVIDIA GPU driver** (do not install a Linux NVIDIA driver inside WSL2).

In **PowerShell**:
```powershell
cd deploy
$key = -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) })
"OMNIVOICE_API_KEY=$key" | Out-File -Encoding ascii .env
New-Item -ItemType Directory -Force -Path omnivoice_data | Out-Null

docker compose -f docker-compose.models.yml up -d
```

---

### 3. AMD + Linux (ROCm + Vulkan)

Requires `/dev/kfd` and `/dev/dri` on the Linux host (ROCm kernel driver).

**Build the ROCm image:**
```bash
docker build -f deploy/Dockerfile.models \
  --build-arg BASE_IMAGE=rocm/pytorch:rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0 \
  --build-arg GPU_FLAVOR=rocm \
  -t custom-voicestudio:models-rocm .
```
*(Or trigger `.github/workflows/docker-models.yml` with `variant=rocm` if runner disk permits.)*

**Run:**
```bash
mkdir -p omnivoice_data
docker run -d --name custom-voicestudio \
  --device=/dev/kfd --device=/dev/dri \
  --group-add video --user 1000:1000 \
  -p 127.0.0.1:3900:3900 \
  -e OMNIVOICE_API_KEY="$(openssl rand -hex 32)" \
  -e OMNIVOICE_DEVICE=rocm \
  -v "$PWD/omnivoice_data:/app/omnivoice_data" \
  custom-voicestudio:models-rocm
```

---

### 4. AMD + Windows (CPU-only in Docker)

Docker Desktop on Windows runs inside a WSL2 Linux VM and **does not expose consumer AMD GPUs for ROCm/CUDA**. For GPU acceleration on AMD + Windows, use the **native Windows install** ([windows-rocm.md](../docs/install/windows-rocm.md) and [cosyvoice-gguf.md](../docs/engines/cosyvoice-gguf.md)).

To run CPU-only in Docker on Windows (**PowerShell**):
```powershell
docker build -f deploy/Dockerfile.models `
  --build-arg BASE_IMAGE=cpu-base `
  --build-arg GPU_FLAVOR=cpu `
  -t custom-voicestudio:models-cpu .

New-Item -ItemType Directory -Force -Path omnivoice_data | Out-Null
$key = -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) })

docker run -d --name custom-voicestudio `
  --user 1000:1000 `
  -p 127.0.0.1:3900:3900 `
  -e "OMNIVOICE_API_KEY=$key" `
  -e OMNIVOICE_DEVICE=cpu `
  -v "${PWD}\omnivoice_data:/app/omnivoice_data" `
  custom-voicestudio:models-cpu
```

---

### 5. M-series Mac (Apple Silicon `arm64`, CPU-only in Docker)

Docker Desktop on macOS runs inside a Linux VM with **no Metal/MPS GPU passthrough**.
- For **native Apple Silicon MPS GPU acceleration**, run VoiceStudio **natively on macOS** ([macos.md](../docs/install/macos.md)).
- For a native **`linux/arm64` CPU-only** Docker container (avoids slow x86_64 emulation):

```bash
docker buildx build --platform linux/arm64 -f deploy/Dockerfile.models \
  --build-arg BASE_IMAGE=cpu-base \
  --build-arg GPU_FLAVOR=cpu \
  -t custom-voicestudio:models-cpu-arm64 --load .

mkdir -p omnivoice_data
docker run -d --name custom-voicestudio \
  --user 1000:1000 \
  -p 127.0.0.1:3900:3900 \
  -e OMNIVOICE_API_KEY="$(openssl rand -hex 32)" \
  -e OMNIVOICE_DEVICE=cpu \
  -v "$PWD/omnivoice_data:/app/omnivoice_data" \
  custom-voicestudio:models-cpu-arm64
```

---

## Offline Mode & Low-RAM Tuning

- **Strict offline mode**: Once weights are cached in `./omnivoice_data/huggingface`, set `-e HF_HUB_OFFLINE=1` (or uncomment `HF_HUB_OFFLINE=1` in [docker-compose.models.yml](docker-compose.models.yml)) for zero Hugging Face network calls.
- **Low-RAM headroom threshold**: Defaults to `6.0` GiB (`OMNIVOICE_LOW_RAM_THRESHOLD_GB=6.0`, `0` to disable). When free system RAM is below this threshold, VoiceStudio evicts resident models before spawning a sidecar and auto-unloads `faster-whisper` after reference transcription.
