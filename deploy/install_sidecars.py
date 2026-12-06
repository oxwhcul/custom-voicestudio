"""Pre-install sidecar venvs during Docker image build for cuda, rocm, or cpu."""
from __future__ import annotations

import os
import platform

import services.sidecar_install as si

flavor = os.environ.get("GPU_FLAVOR", "cuda").strip().lower() or "cuda"
arch = platform.machine().lower()
si._host_family = lambda: flavor

for engine_id in ("voxcpm2", "indextts2", "ming-tts", "confucius4-tts"):
    spec = si.get_spec(engine_id)
    assert spec is not None, f"Missing spec for {engine_id}"
    if engine_id == "indextts2" and (flavor != "cuda" or arch in ("aarch64", "arm64")):
        print(
            f"Skipping sidecar indextts2 for GPU_FLAVOR={flavor}, arch={arch}: "
            "upstream pins torch/torchaudio==2.8.*+cu128"
        )
        continue
    ok, why = si.host_support(spec)
    if not ok:
        print(f"Skipping sidecar {engine_id} for GPU_FLAVOR={flavor}: {why}")
        continue
    job = si._new_job(engine_id)
    si._run_install(spec, job)
    if job["state"] != "succeeded":
        raise RuntimeError(f"Sidecar install failed for {engine_id}: {job}")
    print(f"Pre-installed sidecar {engine_id} ({flavor}) at {si.managed_checkout(spec)}")
