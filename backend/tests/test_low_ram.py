from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import low_ram


def test_low_ram_headroom_respects_threshold(monkeypatch):
    monkeypatch.setattr(low_ram, "free_ram_mb", lambda: 3000.0)
    monkeypatch.delenv("OMNIVOICE_LOW_RAM_THRESHOLD_GB", raising=False)
    assert low_ram.low_ram_headroom() is True
    assert low_ram.low_ram_headroom(2.0) is False

    monkeypatch.setenv("OMNIVOICE_LOW_RAM_THRESHOLD_GB", "0")
    assert low_ram.low_ram_headroom() is False


def test_evict_for_low_ram_unloads_and_trims(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(low_ram, "low_ram_headroom", lambda: True)
    monkeypatch.setattr(low_ram, "free_ram_mb", lambda: 2048.0)
    monkeypatch.setattr(low_ram, "trim_process_memory", lambda: calls.append("trim") or True)

    sb = ModuleType("services.subprocess_backend")
    sb.unload_all_sidecars = lambda exclude=None: calls.append(f"sidecars:{exclude}") or 1  # type: ignore[attr-defined]
    ab = ModuleType("services.asr_backend")
    ab.release_transcription_backend = lambda idle_s=0.0: calls.append("asr") or True  # type: ignore[attr-defined]
    mm = ModuleType("services.model_manager")
    mm.unload_shared_model = lambda: calls.append("unload")  # type: ignore[attr-defined]
    mm.free_vram = lambda: calls.append("free_vram")  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "services.subprocess_backend", sb)
    monkeypatch.setitem(sys.modules, "services.asr_backend", ab)
    monkeypatch.setitem(sys.modules, "services.model_manager", mm)

    assert low_ram.evict_for_low_ram(exclude_sidecar="voxcpm2") is True
    assert calls == ["sidecars:voxcpm2", "asr", "unload", "free_vram", "trim"]


def test_evict_for_low_ram_noop_when_plenty_of_ram(monkeypatch):
    monkeypatch.setattr(low_ram, "low_ram_headroom", lambda: False)
    assert low_ram.evict_for_low_ram(exclude_sidecar="voxcpm2") is False
