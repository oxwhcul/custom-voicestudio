# Custom Voice Studio — Models Docker Deployment

Pre-built **Option A** image (`ghcr.io/oxwhcul/custom-voicestudio:models`) built from [Dockerfile.models](Dockerfile.models):
- **In-process engines**: `omnivoice` (0.6B) + `faster-whisper` ASR (with cuDNN 8 compatibility)
- **Native C++ engine**: `cosyvoice-gguf` (`Lourdle/cosyvoice.cpp` + Vulkan + `Microsoft.ML.OnnxRuntime`)
- **Pre-installed CUDA sidecar venvs** (in `/opt/voicestudio_engines`): `voxcpm2`, `indextts2`, `ming-tts`, `confucius4-tts`
- **Security & low-RAM defaults**: Non-root `USER 1000:1000`, loopback-only `127.0.0.1:3900` compose binding, low-RAM pre-spawn eviction + `malloc_trim(0)`, and model defaults wired to `dkXKwPKhQc50W/*` HF mirrors.

*(Weights download on first use into `./omnivoice_data/huggingface` so you can persist them across container upgrades.)*

---

## Recommended System Resources

| Resource | Minimum | Recommended | Notes |
| :--- | :--- | :--- | :--- |
| **GPU / VRAM** | 6 GB NVIDIA CUDA | 6–8+ GB NVIDIA CUDA | `omnivoice` measured `~1.89 GiB` loaded / `~2.34 GiB` peak VRAM. Load **one engine at a time** on 6 GB VRAM. `ming-tts` requires NVIDIA CUDA. |
| **System RAM** | 8 GB (+ 8–12 GB swap/zram) | **16 GB+** | Measured CPU Peak RAM in CI: `omnivoice` **3,441 MiB**, `faster-whisper` (`large-v3`) **4,438 MiB**, `confucius4-tts` **8,616 MiB**, `indextts2` **10,853 MiB**, `voxcpm2` **11,282 MiB**. |
| **Disk Space** | 40 GB free | 50+ GB SSD | ~15–20 GB for the Docker image + ~20–30 GB for cached Hugging Face weights. |

> [!TIP]
> After starting the container, open **Settings → Performance & Device → Memory & VRAM Benchtest** (or run `docker exec custom-voicestudio python3 scripts/bench_memory.py`) to measure exact RAM and VRAM usage on your hardware.

---

## Prerequisites

If `ghcr.io/oxwhcul/custom-voicestudio:models` is set to **Private** in GitHub Packages, log in first with a GitHub PAT (`read:packages` scope):

```bash
echo "<GITHUB_PAT>" | docker login ghcr.io -u <YOUR_GITHUB_USER> --password-stdin
```

Pull the image:

```bash
docker pull ghcr.io/oxwhcul/custom-voicestudio:models
```

---

## Running by Operating System

### 1. Linux (x86_64 + NVIDIA GPU)

Requires Docker Engine + [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) (`sudo nvidia-ctk runtime configure --runtime=docker`).

**Option A — Docker Compose (recommended):**
```bash
cd deploy
echo "OMNIVOICE_API_KEY=$(openssl rand -hex 32)" > .env
chmod 600 .env
mkdir -p omnivoice_data
docker compose -f docker-compose.models.yml up -d
```

**Option B — `docker run`:**
```bash
mkdir -p omnivoice_data
docker run -d --name custom-voicestudio \
  --gpus all --user 1000:1000 \
  -p 127.0.0.1:3900:3900 \
  -e OMNIVOICE_API_KEY="$(openssl rand -hex 32)" \
  -e OMNIVOICE_DEVICE=cuda \
  -v "$PWD/omnivoice_data:/app/omnivoice_data" \
  ghcr.io/oxwhcul/custom-voicestudio:models
```

Open **`http://127.0.0.1:3900`** in your browser.

---

### 2. Windows (Docker Desktop + WSL2 + NVIDIA GPU)

Requires **Windows 10/11** with **Docker Desktop (WSL2 backend)** and an up-to-date **Windows NVIDIA GPU driver** (do not install a Linux NVIDIA driver inside WSL2).

In **PowerShell**:
```powershell
cd deploy
$key = -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) })
"OMNIVOICE_API_KEY=$key" | Out-File -Encoding ascii .env
New-Item -ItemType Directory -Force -Path omnivoice_data | Out-Null

docker compose -f docker-compose.models.yml up -d
```

Or with `docker run`:
```powershell
New-Item -ItemType Directory -Force -Path omnivoice_data | Out-Null
$key = -join ((1..32) | ForEach-Object { '{0:x2}' -f (Get-Random -Maximum 256) })

docker run -d --name custom-voicestudio `
  --gpus all --user 1000:1000 `
  -p 127.0.0.1:3900:3900 `
  -e "OMNIVOICE_API_KEY=$key" `
  -e OMNIVOICE_DEVICE=cuda `
  -v "${PWD}\omnivoice_data:/app/omnivoice_data" `
  ghcr.io/oxwhcul/custom-voicestudio:models
```

Open **`http://127.0.0.1:3900`** in your browser.

---

### 3. macOS (CPU-only in Docker)

> [!IMPORTANT]
> Docker Desktop on macOS runs inside a Linux VM with **no Metal/MPS or NVIDIA CUDA GPU passthrough**:
> - `ghcr.io/oxwhcul/custom-voicestudio:models` is an `linux/amd64` CUDA image (on Apple Silicon it runs under Rosetta/QEMU emulation and **CPU-only**, which is slow, and `ming-tts` will be unavailable).
> - For native Apple Silicon (MPS) acceleration on macOS, install and run VoiceStudio natively instead of using Docker — see [docs/install/macos.md](../docs/install/macos.md).

If you still want to run the container in CPU-only mode on macOS (omit `--gpus all`):
```bash
mkdir -p omnivoice_data
docker run -d --name custom-voicestudio \
  --user 1000:1000 \
  -p 127.0.0.1:3900:3900 \
  -e OMNIVOICE_API_KEY="$(openssl rand -hex 32)" \
  -e OMNIVOICE_DEVICE=cpu \
  -v "$PWD/omnivoice_data:/app/omnivoice_data" \
  ghcr.io/oxwhcul/custom-voicestudio:models
```

---

## Offline Mode & Low-RAM Tuning

- **Strict offline mode**: Once your chosen engines have downloaded their weights into `./omnivoice_data/huggingface`, add `-e HF_HUB_OFFLINE=1` (or uncomment `HF_HUB_OFFLINE=1` in [docker-compose.models.yml](docker-compose.models.yml)) so the container makes zero Hugging Face network calls.
- **Low-RAM headroom threshold**: By default, VoiceStudio evicts resident models before spawning a sidecar and auto-unloads `faster-whisper` after reference transcription whenever free system RAM is below `6.0` GiB. Override with `-e OMNIVOICE_LOW_RAM_THRESHOLD_GB=8` (or `0` to disable).
