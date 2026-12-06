#!/usr/bin/env python3
"""Per-model RAM & VRAM benchtest CLI (safe isolated subprocesses).

Usage:
    python3 scripts/bench_memory.py
    python3 scripts/bench_memory.py --engines omnivoice,cosyvoice-gguf --markdown
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from services.memory_bench import BENCH_ENGINES, benchmark_engine, free_ram_mb, gpu_vram_used_mb  # noqa: E402


def _fmt_mb(val: float | None) -> str:
    return f"{val:.0f} MiB" if val is not None else "N/A"


def format_markdown(results: list[dict], *, gpu_available: bool) -> str:
    vram_note = "" if gpu_available else " *(no GPU detected — CPU runner)*"
    lines = [
        f"### VoiceStudio Per-Model Memory Benchtest{vram_note}",
        "",
        "| Engine | Status | Peak RAM | Delta RAM | Peak VRAM | Time | Notes |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    for r in results:
        dur = f"{r['duration_s']:.1f}s" if r.get("duration_s") is not None else "—"
        note = (r.get("reason") or "").replace("|", "\\|")
        lines.append(
            f"| `{r['engine']}` | `{r['status']}` | {_fmt_mb(r.get('peak_ram_mb'))} | "
            f"{_fmt_mb(r.get('delta_ram_mb'))} | {_fmt_mb(r.get('peak_vram_mb'))} | {dur} | {note} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark per-model RAM & VRAM usage safely.")
    parser.add_argument(
        "--engines",
        default=",".join(BENCH_ENGINES),
        help=f"Comma-separated engine IDs (default: {','.join(BENCH_ENGINES)})",
    )
    parser.add_argument("--floor-gb", type=float, default=1.5, help="Skip engine if free RAM is below this GiB floor")
    parser.add_argument("--timeout", type=float, default=600.0, help="Per-engine timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown table")
    parser.add_argument("--accept-licences", action="store_true", help="Accept required model licences before running")
    args = parser.parse_args(argv)

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    gpu_avail = gpu_vram_used_mb() is not None
    print(
        f"Running memory benchtest (free_ram={_fmt_mb(free_ram_mb())}, gpu={gpu_avail}, floor={args.floor_gb} GiB)",
        file=sys.stderr,
    )

    results = [benchmark_engine(e, floor_gb=args.floor_gb, timeout_s=args.timeout, accept_licences=args.accept_licences) for e in engines]

    if args.json:
        print(json.dumps({"gpu_available": gpu_avail, "results": results}, indent=2))
    else:
        md = format_markdown(results, gpu_available=gpu_avail)
        print(md)
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write(md + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
