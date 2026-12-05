"""ci.yml runs on one Windows VM, with the Linux checks in WSL; macOS is paused."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
JOBS = WORKFLOW["jobs"]
LINUX = yaml.load((ROOT / ".github/actions/linux-checks/action.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["runs"]["steps"]
spec = importlib.util.spec_from_file_location("ci_areas", ROOT / ".github/scripts/ci_areas.py")
areas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(areas)


def test_one_windows_vm_runs_everything_but_the_paused_macos():
    # approve-external only gets a runner for pull requests from forks.
    assert {name for name in JOBS if name != "approve-external"} == {"windows", "macos"}
    assert JOBS["windows"]["runs-on"] == "windows-2025"
    assert JOBS["macos"]["if"].startswith("${{ false &&")


def test_the_schedule_runs_the_security_scans_only():
    job = JOBS["windows"]
    assert job["permissions"]["security-events"] == "write"
    assert "schedule" not in job["if"]
    for step in job["steps"]:
        if step.get("name", "").startswith("Setup "):
            assert "github.event_name != 'schedule'" in step["if"], step
    names = [step.get("name", "") for step in LINUX]
    for step in LINUX[names.index("bun audit (Electron)") + 1:]:
        assert "github.event_name != 'schedule'" in step["if"], step


def test_the_linux_side_runs_after_the_windows_checks():
    steps = JOBS["windows"]["steps"]
    linux = next(i for i, step in enumerate(steps) if step.get("id") == "linux")
    assert "background" not in steps[linux]
    assert steps[linux]["uses"] == "./.github/actions/linux-checks"
    # Only the memory report follows it, and a Windows failure does not skip it.
    assert [step.get("cancel") or step.get("name") for step in steps[linux + 1:]] == ["memory", "Report peak memory use"]
    assert steps[linux]["if"] == "${{ !cancelled() }}"


def test_android_is_paused():
    linux = next(step for step in JOBS["windows"]["steps"] if step.get("id") == "linux")
    assert linux["with"]["mobile"] == "false"


@pytest.mark.parametrize("job", ["windows", "macos"])
def test_a_failed_step_does_not_hide_later_results(job):
    for step in JOBS[job]["steps"][1:] + (LINUX if job == "windows" else []):
        if step.keys() & {"wait", "cancel", "background"}:
            continue  # these take no condition and always run
        assert step["if"].startswith(("${{ !cancelled()", "${{ always()", "${{ failure()")), step


@pytest.mark.parametrize("path,pattern,expected", [
    ("mobile/android/app/x.kt", "mobile/**", True),
    ("scripts/install.sh", "scripts/install.sh", True),
    ("electron/tests/shell-installer.test.mjs", "electron/tests/*installer*", True),
    ("electron/tests/a/installer.mjs", "electron/tests/*installer*", False),
    ("docs/mobile/x.md", "mobile/**", False),
])
def test_path_globs(path, pattern, expected):
    assert areas.matches(path, pattern) is expected


def test_selection_is_conservative():
    assert all(areas.select("workflow_dispatch", None).values())
    assert not any(areas.select("schedule", None).values())
    unknown = areas.select("push", None)
    assert unknown["mobile"] and not unknown["cosyvoice"], "cosyvoice runs on pull requests only"
    assert not any(areas.select("push", ["backend/other.py"]).values())
    assert areas.select("pull_request", ["mobile/x"])["mobile"]


def test_wsl_steps_wait_for_wsl_and_receive_their_variables():
    forwarded = {name.split("/")[0] for name in JOBS["windows"]["env"]["WSLENV"].split(":")}
    wsl = [step for step in LINUX if step.get("shell") == "wslbash {0}"]
    assert wsl
    for step in wsl:
        assert "steps.wsl.outcome == 'success'" in step["if"], step
        assert set(step.get("env", {})) <= forwarded, step


def test_the_action_reads_only_its_own_steps_and_inputs():
    text = (ROOT / ".github/actions/linux-checks/action.yml").read_text(encoding="utf-8")
    own = {step["id"] for step in LINUX if "id" in step}
    assert set(re.findall(r"steps\.([\w-]+)\.", text)) <= own
