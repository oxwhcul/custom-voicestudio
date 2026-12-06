"""Low-RAM headroom detection, heap trimming, and pre-load model eviction.

Stdlib-only so both the main FastAPI backend and isolated sidecar venvs can
import it directly without extra dependencies.
"""
from __future__ import annotations

import ctypes
import gc
import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger("omnivoice.low_ram")

DEFAULT_THRESHOLD_GB = 6.0


def free_ram_mb() -> float | None:
    """Return available system RAM in MiB from /proc/meminfo, or None."""
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemAvailable:"):
                    return round(float(line.split()[1]) / 1024.0, 1)
        except Exception:
            pass
    return None


def low_ram_headroom(threshold_gb: float | None = None) -> bool:
    """True when available system RAM is below the configured threshold."""
    if threshold_gb is None:
        raw = os.environ.get("OMNIVOICE_LOW_RAM_THRESHOLD_GB", "").strip()
        try:
            threshold_gb = float(raw) if raw else DEFAULT_THRESHOLD_GB
        except ValueError:
            threshold_gb = DEFAULT_THRESHOLD_GB
    if threshold_gb <= 0:
        return False
    avail = free_ram_mb()
    if avail is None:
        return False
    return avail < (threshold_gb * 1024.0)


def trim_process_memory() -> bool:
    """Run Python GC and ask glibc to return freed heap pages to the OS."""
    gc.collect()
    if sys.platform != "linux":
        return False
    try:
        libc = ctypes.CDLL("libc.so.6")
        return bool(libc.malloc_trim(0))
    except Exception:
        return False


def evict_for_low_ram(*, exclude_sidecar: str | None = None) -> bool:
    """Evict resident in-process TTS/ASR and idle sidecars when RAM is tight."""
    if not low_ram_headroom():
        return False

    avail = free_ram_mb()
    logger.info(
        "Low system RAM headroom detected (%.0f MiB free); evicting resident models before loading %s",
        avail or 0.0,
        exclude_sidecar or "engine",
    )

    try:
        from services import subprocess_backend

        subprocess_backend.unload_all_sidecars(exclude=exclude_sidecar)
    except Exception:
        logger.debug("unload_all_sidecars skipped during low-RAM eviction", exc_info=True)

    try:
        from services import asr_backend

        asr_backend.release_transcription_backend(0.0)
    except Exception:
        logger.debug("release_transcription_backend skipped during low-RAM eviction", exc_info=True)

    try:
        from services import model_manager as mm

        mm.unload_shared_model()
    except Exception:
        pass

    try:
        from services import model_manager as mm

        mm.free_vram()
    except Exception:
        logger.debug("free_vram skipped during low-RAM eviction", exc_info=True)

    trim_process_memory()
    return True
