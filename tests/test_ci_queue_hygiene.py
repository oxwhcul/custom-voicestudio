"""CI must not pile up runs: superseded PR runs cancel, and bots never take a runner.

A contributor force-pushed ~65 PR branches at once (04:20 UTC) and 362 runs queued:
one CI run per push, plus a scam-guard run per review-bot comment.
"""
from __future__ import annotations

from pathlib import Path
import re

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))


def test_ci_cancels_superseded_pr_and_dev_runs_but_never_main_commits():
    concurrency = _load("ci.yml")["concurrency"]
    assert "pull_request.number" in concurrency["group"]
    assert concurrency["group"].endswith("github.sha }}"), "main pushes are keyed by commit"
    assert "&& 'dev')" in concurrency["group"], "dev pushes share one group"
    assert concurrency["cancel-in-progress"] == "${{ github.event_name == 'pull_request' || github.event_name == 'push' && github.ref == 'refs/heads/dev' }}"


def test_workflows_do_not_schedule_retired_macos_runners():
    # Parse first: historical comments are fine, scheduling an unavailable image is not.
    # macOS 14 is already in scheduled brownout and retires on November 2, 2026.
    retired = re.compile(r"\bmacos-(?:1[0-4])(?:-(?:large|xlarge))?\b")
    offenders = {}
    for path in (ROOT / ".github/workflows").glob("*.y*ml"):
        labels = retired.findall(yaml.safe_dump(_load(path.name)))
        if labels:
            offenders[path.name] = sorted(set(labels))
    assert not offenders, f"Use a maintained macOS runner: {offenders}"
