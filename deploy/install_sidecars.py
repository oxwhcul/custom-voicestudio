"""Pre-install CUDA sidecar venvs during Docker image build."""
from __future__ import annotations

import services.sidecar_install as si

# Force CUDA wheel selection during GPU-less docker build
si._host_family = lambda: "cuda"

for engine_id in ("voxcpm2", "indextts2", "ming-tts", "confucius4-tts"):
    spec = si.get_spec(engine_id)
    assert spec is not None, f"Missing spec for {engine_id}"
    job = si._new_job(engine_id)
    si._run_install(spec, job)
    if job["state"] != "succeeded":
        raise RuntimeError(f"Sidecar install failed for {engine_id}: {job}")
    print(f"Pre-installed sidecar {engine_id} at {si.managed_checkout(spec)}")
