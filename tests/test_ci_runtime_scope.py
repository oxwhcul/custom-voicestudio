"""Documentation and test-only changes skip builds without hiding runtime edits."""
import base64
import importlib.util
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ci_scope", ROOT / ".github/scripts/ci_scope.py")
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)


@pytest.mark.parametrize("path", [
    "README.md", "docs/install/windows.md", "docs/readme/README_CN.md",
    "docs/sponsors/spicrawl.svg", "changelog.d/3721.docs.md", "mobile/README.md",
    "tests/test_mobile_contract.py", "electron/src/main/data-relocation.test.ts",
    "electron/tests/workflow-execution-smoke.mjs", "conftest.py",
    "mobile/android/app/src/test/kotlin/ExampleTest.kt",
    "mobile/android/app/src/androidTest/kotlin/ExampleTest.kt",
    "mobile/ios/VoiceStudioKit/Tests/VoiceStudioKitTests/ExampleTests.swift",
    "mobile/ios/VoiceStudioUITests/ExampleTests.swift",
])
def test_documentation_and_tests_skip_runtime_builds(path):
    assert not scope.runtime_needed([{"status": "modified", "filename": path}], 3000)


@pytest.mark.parametrize("path", [
    "electron/src/main/backend.ts", "backend/core/config.py", "mobile/contract/models.json",
    "mobile/android/features/src/main/kotlin/Example.kt", "mobile/ios/VoiceStudio/App.swift",
    "docs/logo.svg", "docs/logo.png", "docs/licensing/model-license-data.json", "package.json", "bun.lock", "pyproject.toml",
    ".github/workflows/ci.yml", ".github/scripts/ci_scope.py", "scripts/prepare_resources.py",
])
def test_mixed_changes_still_run_runtime_builds(path):
    assert scope.runtime_needed([
        {"status": "modified", "filename": "README.md"},
        {"status": "modified", "filename": path},
    ], 3000)


def _crawler_harness() -> set[str]:
    """What the UI crawler job runs, plus every module those files import by relative path.

    Roots: the crawl step's script and the Vite config its `smoke:server` serves, read from
    the workflow and electron/package.json so a renamed entry point cannot drop out.
    """
    ci = "".join(path.read_text(encoding="utf-8") for path in
                 (ROOT / ".github/workflows/ci.yml", ROOT / ".github/actions/linux-checks/action.yml") if path.exists())
    script = re.search(r"^\s*node (electron/tests/ui-crawler\.mjs)(?: \|\| status=1)?\s*$", ci, re.M).group(1)
    smoke = json.loads((ROOT / "electron/package.json").read_text(encoding="utf-8"))["scripts"]["smoke:server"]
    config = "electron/" + re.search(r"--config (\S+)", smoke).group(1)
    assert "smoke:server" in ci
    seen, todo = set(), [script, config]
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        source = (ROOT / path).read_text(encoding="utf-8")
        # `import x from './a'`, `export { x } from './a'`, `import './a'` and `import('./a')`.
        for spec in re.findall(r"""(?:\bfrom|\bimport)\s*\(?\s*['"](\.{1,2}/[^'"]+)['"]""", source):
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
            if resolved.startswith("electron/tests/"):  # app code outside tests/ is runtime anyway
                todo.append(resolved)
    return seen


def test_crawler_harness_changes_run_the_crawler():
    # PR #4008 changed only the crawler and was classified test-only, so the crawler job that
    # should have proven the change skipped itself. The smoke server's config and its imports
    # count too: a helper either one imports must be in CI_HARNESS.
    harness = _crawler_harness()
    assert {"electron/tests/crawler-settle.mjs", "electron/tests/crawler-shards.mjs",
            "electron/tests/renderer-smoke.vite.config.mjs"} <= harness
    assert harness <= scope.CI_HARNESS, f"add to CI_HARNESS: {sorted(harness - scope.CI_HARNESS)}"
    for path in sorted(scope.CI_HARNESS):
        assert (ROOT / path).is_file(), path
        assert scope.runtime_needed([{"status": "modified", "filename": path}], 3000), path
    # The crawler's own unit tests and other smokes keep the test-only skip.
    assert not scope.runtime_needed([{"status": "modified", "filename": "electron/tests/ui-crawler.test.mjs"}], 3000)


def test_crawler_harness_follows_the_smoke_server_config_imports(tmp_path, monkeypatch):
    # A helper only the Vite config imports is part of the harness, as is one only ui-crawler imports.
    for path, body in {
        ".github/workflows/ci.yml": "      run: |\n          bun run --cwd electron smoke:server &\n          node electron/tests/ui-crawler.mjs\n",
        "electron/package.json": json.dumps({"scripts": {"smoke:server": "vite --config tests/smoke.config.mjs"}}),
        "electron/tests/ui-crawler.mjs": "import { a } from './a.mjs';\n",
        "electron/tests/a.mjs": "export const a = 1;\n",
        "electron/tests/smoke.config.mjs": "import './proxy.mjs';\nimport { x } from '../src/app.ts';\n",
        "electron/tests/proxy.mjs": "export {} from './proxy-rules.mjs';\n",
        "electron/tests/proxy-rules.mjs": "",
    }.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(body, encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    assert _crawler_harness() == {f"electron/tests/{name}" for name in
                                  ("ui-crawler.mjs", "a.mjs", "smoke.config.mjs", "proxy.mjs", "proxy-rules.mjs")}


def test_rename_cannot_hide_deleted_runtime_code_behind_a_documentation_name():
    assert scope.runtime_needed([{"status": "renamed", "filename": "docs/old-code.md",
                                  "previous_filename": "electron/src/main/backend.ts"}], 3000)
    assert not scope.runtime_needed([{"status": "renamed", "filename": "docs/new.md",
                                      "previous_filename": "docs/old.md"}], 3000)
    assert scope.runtime_needed([{"status": "renamed", "filename": "docs/new.md"}], 3000)


@pytest.mark.parametrize("limit", [300, 3000])
def test_empty_or_truncated_change_lists_run_everything(limit):
    assert scope.runtime_needed([], limit)
    assert scope.runtime_needed([{"status": "modified", "filename": "README.md"}] * limit, limit)


@pytest.mark.parametrize("event_name,event", [
    ("pull_request", {"number": 1}),
    ("push", {"before": "a" * 40, "after": "b" * 40}),
    ("merge_group", {"merge_group": {"base_sha": "a" * 40, "head_sha": "b" * 40}}),
])
def test_api_scope_covers_pr_push_and_merge_queue(monkeypatch, event_name, event):
    requests = []
    def run(args, **kwargs):
        requests.append(args)
        files = [{"status": "modified", "filename": "README.md"}]
        return subprocess.CompletedProcess(args, 0, json.dumps([files] if event_name == "pull_request" else files))
    monkeypatch.setattr(scope.subprocess, "run", run)
    assert not scope.detect(event_name, event, "owner/repo")
    if event_name == "pull_request":
        assert "--paginate" in requests[0] and "--slurp" in requests[0]
        assert "--jq" not in requests[0], "gh cannot combine --slurp with --jq"
    else:
        assert "/compare/" in requests[0][2]


def test_detection_failure_emits_runtime_true(tmp_path, monkeypatch):
    event = tmp_path / "event.json"
    event.write_text('{"number": 1}')
    output = tmp_path / "output"
    for key, value in {"GITHUB_EVENT_PATH": str(event), "GITHUB_EVENT_NAME": "pull_request",
                       "GITHUB_REPOSITORY": "owner/repo", "GITHUB_OUTPUT": str(output)}.items():
        monkeypatch.setenv(key, value)
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "gh")
    monkeypatch.setattr(scope.subprocess, "run", fail)
    scope.main()
    assert output.read_text(encoding="utf-8") == "runtime=true\n"


@pytest.mark.parametrize("event", ["workflow_dispatch", "schedule", "release"])
def test_manual_and_scheduled_runs_remain_full(event):
    assert scope.detect(event, {}, "owner/repo")


# ── The CLA hold ────────────────────────────────────────────────────────

ALICE = {"login": "alice", "id": 1001, "type": "User"}


def _scope_main(tmp_path, monkeypatch, event_name, event, api, argv=()):
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    output = tmp_path / "output"
    for key, value in {"GITHUB_EVENT_PATH": str(path), "GITHUB_EVENT_NAME": event_name,
                       "GITHUB_REPOSITORY": "owner/repo", "GITHUB_OUTPUT": str(output)}.items():
        monkeypatch.setenv(key, value)
    calls = []

    def run(args, **kwargs):
        calls.append(args[2])
        return subprocess.CompletedProcess(args, 0, json.dumps(api(args[2])))

    monkeypatch.setattr(scope.subprocess, "run", run)
    monkeypatch.setattr(scope.sys, "argv", ["ci_scope.py", *argv])
    scope.main()
    return output.read_text(encoding="utf-8"), calls


def _api(signed_ids, labels=()):
    store = {"signatures": [{"id": i} for i in signed_ids]}

    def answer(endpoint):
        if endpoint.endswith("/files"):
            return [[{"status": "modified", "filename": "backend/core/config.py"}]]
        if "/contents/" in endpoint:
            assert endpoint.endswith("?ref=cla-signatures")
            return {"content": base64.b64encode(json.dumps(store).encode()).decode()}
        return {"user": ALICE, "labels": [{"name": n} for n in labels]}
    return answer


@pytest.mark.parametrize("job", ["windows", "macos"])
def test_every_ci_job_uses_the_conservative_runtime_classifier(job):
    workflow = yaml.load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    steps = workflow["jobs"][job]["steps"]
    assert any(s.get("run") == "python3 .github/scripts/ci_scope.py" and s.get("id") == "scope" for s in steps)
    tested = next(s for s in steps if s.get("name") == "Run smoke tests")
    assert "steps.scope.outputs.runtime != 'false'" in tested["if"]
