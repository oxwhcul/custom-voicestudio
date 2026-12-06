"""Per-engine isolated RAM and VRAM benchtest runner.

Runs each engine in a fresh child subprocess (which also captures any sidecar
subprocesses spawned by voxcpm2, indextts2, ming-tts, confucius4-tts, or
cosyvoice_gguf) while polling process-tree RSS and ``nvidia-smi`` VRAM usage.
Checks available system RAM before each engine so it skips safely instead of
triggering an OOM kill.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any

logger = logging.getLogger("omnivoice.memory_bench")

BENCH_ENGINES: tuple[str, ...] = (
    "omnivoice",
    "cosyvoice-gguf",
    "voxcpm2",
    "indextts2",
    "ming-tts",
    "confucius4-tts",
    "faster-whisper",
)

_LOCK = threading.Lock()
_STATE: dict[str, Any] = {
    "running": False,
    "current_engine": None,
    "started_at": None,
    "finished_at": None,
    "results": [],
    "error": None,
}


def free_ram_mb() -> float | None:
    """Return available system RAM in MiB, or None if unavailable."""
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemAvailable:"):
                    kb = float(line.split()[1])
                    return round(kb / 1024.0, 1)
        except Exception:
            pass
    try:
        import psutil  # type: ignore[import-not-found]

        return round(psutil.virtual_memory().available / (1024.0 * 1024.0), 1)
    except Exception:
        return None


def gpu_vram_used_mb() -> float | None:
    """Return total used CUDA VRAM in MiB via nvidia-smi, or None if no GPU."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    try:
        out = subprocess.check_output(
            [smi, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
        ).strip()
        if not out:
            return None
        first = out.splitlines()[0].strip()
        return float(first)
    except Exception:
        return None


def process_tree_rss_mb(root_pid: int) -> float:
    """Sum RSS in MiB for *root_pid* and all of its descendant processes."""
    try:
        out = subprocess.check_output(
            ["ps", "-eo", "pid=,ppid=,rss="],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return 0.0

    children: dict[int, list[int]] = {}
    rss_kb: dict[int, float] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
            kb = float(parts[2])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
        rss_kb[pid] = kb

    total_kb = 0.0
    stack = [root_pid]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        total_kb += rss_kb.get(cur, 0.0)
        stack.extend(children.get(cur, ()))
    return round(total_kb / 1024.0, 1)


def _write_silent_wav(path: Path, seconds: float = 1.0, sample_rate: int = 16000) -> None:
    frames = int(seconds * sample_rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frames)


def _accept_missing_licences(exc: Exception) -> bool:
    from services import model_acceptance

    models = getattr(exc, 'models', None) or []
    if not models:
        return False
    for m in models:
        repo_id = m.get('repo_id')
        fp = m.get('fingerprint')
        if repo_id and fp:
            model_acceptance.accept(repo_id, fp)
    return True


def _execute_engine(engine_id: str) -> dict[str, Any] | None:
    if engine_id == "faster-whisper":
        from services import asr_backend

        backend = asr_backend.FasterWhisperBackend()
        ok, reason = backend.is_available()
        if not ok:
            return {"status": "skipped", "reason": reason}
        with tempfile.TemporaryDirectory(prefix="vs-bench-asr-") as tmp:
            wav_path = Path(tmp) / "silence.wav"
            _write_silent_wav(wav_path)
            backend.transcribe(str(wav_path))
    else:
        from services import tts_backend

        backend_cls = tts_backend.get_backend_class(engine_id)
        backend = backend_cls()
        ok, reason = backend.is_available()
        if not ok:
            return {"status": "skipped", "reason": reason}
        if getattr(backend, "gpu_compat", None) == ("cuda",) and gpu_vram_used_mb() is None:
            return {"status": "skipped", "reason": "Requires NVIDIA CUDA GPU"}
        with tempfile.TemporaryDirectory(prefix="vs-bench-tts-") as tmp:
            if not getattr(backend, "supports_voice_design", True):
                ref_wav = Path(tmp) / "ref.wav"
                _write_silent_wav(ref_wav, seconds=1.5)
                backend.generate(
                    text="Hello, world.",
                    language="en",
                    ref_audio=str(ref_wav),
                    ref_text="Hello.",
                )
            else:
                backend.generate(text="Hello, world.", language="en")
    return None


def _run_worker(engine_id: str, *, accept_licences: bool = False) -> dict[str, Any]:
    """Executed inside the isolated child process to load + run one engine."""
    t0 = time.perf_counter()
    try:
        try:
            from core import database

            database.init_db()
        except Exception:
            pass
        try:
            early = _execute_engine(engine_id)
        except Exception as exc:
            if accept_licences and type(exc).__name__ == "ModelLicenceNotAccepted" and _accept_missing_licences(exc):
                early = _execute_engine(engine_id)
            else:
                raise
        if early is not None:
            return early

        try:
            from services import model_manager as mm

            mm.free_vram()
        except Exception:
            pass

        return {"status": "ok", "duration_s": round(time.perf_counter() - t0, 2)}
    except Exception as exc:
        return {
            "status": "error",
            "reason": f"{type(exc).__name__}: {exc}",
            "duration_s": round(time.perf_counter() - t0, 2),
        }


def benchmark_engine(
    engine_id: str,
    *,
    floor_gb: float = 1.5,
    timeout_s: float = 600.0,
    accept_licences: bool = False,
) -> dict[str, Any]:
    """Benchmark one engine in an isolated subprocess with RAM safety guard."""
    avail_mb = free_ram_mb()
    floor_mb = floor_gb * 1024.0
    if avail_mb is not None and avail_mb < floor_mb:
        return {
            "engine": engine_id,
            "status": "skipped",
            "reason": f"Free RAM {avail_mb:.0f} MiB below {floor_mb:.0f} MiB safety floor",
            "peak_ram_mb": None,
            "delta_ram_mb": None,
            "peak_vram_mb": None,
            "delta_vram_mb": None,
            "duration_s": None,
        }

    baseline_vram = gpu_vram_used_mb()
    peak_vram = baseline_vram
    peak_ram = 0.0
    baseline_ram: float | None = None

    backend_dir = str(Path(__file__).resolve().parents[1])
    env = os.environ.copy()
    env["PYTHONPATH"] = backend_dir + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.setdefault("OMNIVOICE_DISABLE_FILE_LOG", "1")

    t0 = time.perf_counter()
    cmd = [sys.executable, "-m", "services.memory_bench", "--worker", engine_id]
    if accept_licences:
        cmd.append("--accept-licences")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )

    timed_out = False
    while proc.poll() is None:
        rss = process_tree_rss_mb(proc.pid)
        if rss > 0:
            if baseline_ram is None:
                baseline_ram = rss
            peak_ram = max(peak_ram, rss)
        vram = gpu_vram_used_mb()
        if vram is not None:
            peak_vram = vram if peak_vram is None else max(peak_vram, vram)
        if time.perf_counter() - t0 > timeout_s:
            timed_out = True
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            break
        time.sleep(0.2)

    stdout, stderr = proc.communicate()
    elapsed = round(time.perf_counter() - t0, 2)

    if timed_out:
        return {
            "engine": engine_id,
            "status": "error",
            "reason": f"Timed out after {timeout_s:.0f}s",
            "peak_ram_mb": round(peak_ram, 1) if peak_ram else None,
            "delta_ram_mb": round(peak_ram - baseline_ram, 1) if baseline_ram is not None else None,
            "peak_vram_mb": round(peak_vram, 1) if peak_vram is not None else None,
            "delta_vram_mb": (
                round(peak_vram - baseline_vram, 1)
                if peak_vram is not None and baseline_vram is not None
                else None
            ),
            "duration_s": elapsed,
        }

    worker_payload: dict[str, Any] = {}
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                worker_payload = json.loads(line)
                break
            except json.JSONDecodeError:
                pass

    status = worker_payload.get("status") or ("ok" if proc.returncode == 0 else "error")
    reason = worker_payload.get("reason")
    if status == "error" and not reason:
        reason = (stderr or "").strip().splitlines()[-1] if (stderr or "").strip() else f"exit code {proc.returncode}"

    return {
        "engine": engine_id,
        "status": status,
        "reason": reason,
        "peak_ram_mb": round(peak_ram, 1) if peak_ram else None,
        "delta_ram_mb": round(peak_ram - baseline_ram, 1) if baseline_ram is not None else None,
        "peak_vram_mb": round(peak_vram, 1) if peak_vram is not None else None,
        "delta_vram_mb": (
            round(peak_vram - baseline_vram, 1)
            if peak_vram is not None and baseline_vram is not None
            else None
        ),
        "duration_s": worker_payload.get("duration_s", elapsed),
    }


def get_bench_state() -> dict[str, Any]:
    """Return a snapshot of the current/last memory benchtest run."""
    with _LOCK:
        snap = {
            "running": _STATE["running"],
            "current_engine": _STATE["current_engine"],
            "started_at": _STATE["started_at"],
            "finished_at": _STATE["finished_at"],
            "results": list(_STATE["results"]),
            "error": _STATE["error"],
        }
    snap["available_engines"] = list(BENCH_ENGINES)
    snap["free_ram_mb"] = free_ram_mb()
    snap["gpu_available"] = gpu_vram_used_mb() is not None
    return snap


def _run_job(engines: list[str], floor_gb: float) -> None:
    try:
        try:
            from services import model_manager as mm

            mm.free_vram()
        except Exception:
            pass

        results: list[dict[str, Any]] = []
        for eid in engines:
            with _LOCK:
                _STATE["current_engine"] = eid
            res = benchmark_engine(eid, floor_gb=floor_gb)
            results.append(res)
            with _LOCK:
                _STATE["results"] = list(results)
    except Exception as exc:
        logger.exception("memory bench job failed")
        with _LOCK:
            _STATE["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with _LOCK:
            _STATE["running"] = False
            _STATE["current_engine"] = None
            _STATE["finished_at"] = time.time()


def start_bench_job(
    engines: list[str] | None = None,
    *,
    floor_gb: float = 1.5,
) -> dict[str, Any]:
    """Start a background memory benchtest if one is not already running."""
    selected = [e for e in (engines or list(BENCH_ENGINES)) if e in BENCH_ENGINES]
    if not selected:
        raise ValueError("No valid benchmark engines selected")

    with _LOCK:
        if _STATE["running"]:
            return {"status": "already_running", **get_bench_state_unlocked()}
        _STATE["running"] = True
        _STATE["current_engine"] = selected[0]
        _STATE["started_at"] = time.time()
        _STATE["finished_at"] = None
        _STATE["results"] = []
        _STATE["error"] = None

    th = threading.Thread(target=_run_job, args=(selected, floor_gb), daemon=True, name="memory-bench")
    th.start()
    return {"status": "started", **get_bench_state()}


def get_bench_state_unlocked() -> dict[str, Any]:
    return {
        "running": _STATE["running"],
        "current_engine": _STATE["current_engine"],
        "started_at": _STATE["started_at"],
        "finished_at": _STATE["finished_at"],
        "results": list(_STATE["results"]),
        "error": _STATE["error"],
        "available_engines": list(BENCH_ENGINES),
        "free_ram_mb": free_ram_mb(),
        "gpu_available": gpu_vram_used_mb() is not None,
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Memory bench worker")
    parser.add_argument("--worker", required=True, help="Engine ID to run in worker mode")
    parser.add_argument("--accept-licences", action="store_true", help="Accept model licences in worker")
    args = parser.parse_args(argv)
    payload = _run_worker(args.worker, accept_licences=args.accept_licences)
    print(json.dumps(payload), flush=True)
    return 0 if payload.get("status") in ("ok", "skipped") else 1


if __name__ == "__main__":
    raise SystemExit(_main())
