"""Which path-filtered parts of CI a change needs.

One job per operating system runs every check, so the filters that used to be
workflow `paths:` live here. Any doubt (no file list, manual or scheduled run,
truncated or failed API call) selects everything the event allows.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess

AREAS: dict[str, dict[str, list[str]]] = {
    "mobile": {
        "pull_request": [
            "mobile/**",
            "docs/logo.svg",
            "scripts/prepare_mobile_contributors.py",
            "scripts/export-mobile-contributors.ts",
            "electron/src/renderer/src/components/brand-icons.tsx",
            "electron/src/renderer/src/features/home/contributors/**",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ],
        "push": [
            "mobile/**",
            "docs/logo.svg",
            "scripts/prepare_mobile_contributors.py",
            "scripts/export-mobile-contributors.ts",
            "electron/src/renderer/src/components/brand-icons.tsx",
            "electron/src/renderer/src/features/home/contributors/**",
            "electron/src/renderer/src/i18n/locales/**",
            "electron/src/shared/languages.json",
            "package.json",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ]
    },
    "install": {
        "pull_request": [
            "scripts/install.sh",
            "scripts/install.ps1",
            "scripts/setup-api.mjs",
            "scripts/setup.py",
            "scripts/cli_install_smoke.py",
            "package.json",
            "bun.lock",
            "uv.lock",
            "pyproject.toml",
            "vendor/wheels/**",
            "config/**",
            "store/**",
            "electron/package.json",
            "electron/electron-builder.config.mjs",
            "electron/build/**",
            "electron/native-helper-build.mjs",
            "electron/cli-bundle.mjs",
            "electron/omnivoice-tts-bundle.mjs",
            "electron/mas-runtime-bundle.mjs",
            "electron/snap-template-payload.mjs",
            "electron/packaging/**",
            "electron/scripts/**",
            "electron/tests/*installer*",
            "native/desktop-bridge/**",
            "cli/**",
            "backend/main.py",
            "README.md",
            "LICENSE",
            "LICENSE-NOTICE.md",
            "scripts/windows-rocm-recipe.json",
            "scripts/smoke_windows_rocm.py",
            "electron/*vite*.config.ts",
            "electron/T3CODE-LICENSE.txt",
            "deploy/install-worker/**",
            "backend/services/sidecar_*.py",
            "backend/services/rocm_sidecar_index.py",
            "backend/services/media_tools.py",
            "backend/services/endpoint_race.py",
            "electron/src/main/setup-*.ts",
            "electron/src/main/runtime-*.ts",
            "electron/src/main/bundled-runtime.ts",
            "electron/src/main/python-runtime-discovery.ts",
            "electron/src/main/wheel-prefetch.ts",
            "electron/src/main/pypi-mirror.ts",
            "electron/src/main/install-doctor.ts",
            "electron/src/main/uninstall-*.ts",
            ".github/scripts/apt-retry.sh",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ],
        "push": [
            "scripts/install.sh",
            "scripts/install.ps1",
            "scripts/setup-api.mjs",
            "scripts/setup.py",
            "scripts/cli_install_smoke.py",
            "package.json",
            "bun.lock",
            "uv.lock",
            "pyproject.toml",
            "vendor/wheels/**",
            "config/**",
            "store/**",
            "electron/package.json",
            "electron/electron-builder.config.mjs",
            "electron/build/**",
            "electron/native-helper-build.mjs",
            "electron/cli-bundle.mjs",
            "electron/omnivoice-tts-bundle.mjs",
            "electron/mas-runtime-bundle.mjs",
            "electron/snap-template-payload.mjs",
            "electron/packaging/**",
            "electron/scripts/**",
            "electron/tests/*installer*",
            "native/desktop-bridge/**",
            "cli/**",
            "backend/main.py",
            "README.md",
            "LICENSE",
            "LICENSE-NOTICE.md",
            "scripts/windows-rocm-recipe.json",
            "scripts/smoke_windows_rocm.py",
            "electron/*vite*.config.ts",
            "electron/T3CODE-LICENSE.txt",
            "deploy/install-worker/**",
            "backend/services/sidecar_*.py",
            "backend/services/rocm_sidecar_index.py",
            "backend/services/media_tools.py",
            "backend/services/endpoint_race.py",
            "electron/src/main/setup-*.ts",
            "electron/src/main/runtime-*.ts",
            "electron/src/main/bundled-runtime.ts",
            "electron/src/main/python-runtime-discovery.ts",
            "electron/src/main/wheel-prefetch.ts",
            "electron/src/main/pypi-mirror.ts",
            "electron/src/main/install-doctor.ts",
            "electron/src/main/uninstall-*.ts",
            ".github/scripts/apt-retry.sh",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ]
    },
    "cosyvoice": {
        "pull_request": [
            "backend/services/sidecar_install.py",
            "backend/engines/cosyvoice_subprocess/**",
            "scripts/smoke-cosyvoice-dependencies.py",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ]
    },
    "contracts": {
        "pull_request": [
            ".github/workflows/**",
            ".github/actions/**",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ],
        "push": [
            ".github/workflows/**",
            ".github/actions/**",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ]
    },
    "rocm": {
        "pull_request": [
            "scripts/windows-rocm-recipe.json",
            "backend/core/windows_rocm/**",
            "backend/core/device_caps.py",
            "tests/test_windows_rocm_*.py",
            "docs/install/windows-rocm.md",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ],
        "push": [
            "scripts/windows-rocm-recipe.json",
            "backend/core/windows_rocm/**",
            "backend/core/device_caps.py",
            "tests/test_windows_rocm_*.py",
            "docs/install/windows-rocm.md",
            ".github/workflows/ci.yml",
            ".github/actions/linux-checks/**",
            ".github/scripts/wsl/**"
        ]
    }
}

def matches(path: str, pattern: str) -> bool:
    """GitHub `paths:` globbing: `**` crosses directories, `*` does not."""
    regex = "".join(".*" if part == "**" else "[^/]*" if part == "*" else re.escape(part)
                    for part in re.split(r"(\*\*|\*)", pattern))
    return re.fullmatch(regex, path) is not None


def select(event_name: str, files: list[str] | None) -> dict[str, bool]:
    chosen = {}
    for area, events in AREAS.items():
        # The merge queue checks what its pull requests would; it has no file list.
        kind = "pull_request" if event_name == "merge_group" else event_name
        if kind in ("pull_request", "push"):
            patterns = events.get(kind)
            chosen[area] = patterns is not None and (
                files is None or any(matches(f, p) for f in files for p in patterns))
        else:
            chosen[area] = event_name == "workflow_dispatch"
    return chosen


def changed_files(event_name: str, event: dict, repo: str) -> list[str] | None:
    if event_name == "pull_request":
        endpoint, limit = f"repos/{repo}/pulls/{int(event['number'])}/files", 3000
        args = ["--paginate", "--jq", ".[] | .filename, .previous_filename // empty"]
    elif event_name == "push":
        base, head = event.get("before", ""), event.get("after", "")
        if not all(re.fullmatch(r"[0-9a-f]{40}", sha) and set(sha) != {"0"} for sha in (base, head)):
            return None
        endpoint, limit = f"repos/{repo}/compare/{base}...{head}", 300
        args = ["--jq", ".files[] | .filename, .previous_filename // empty"]
    else:
        return None
    out = subprocess.run(["gh", "api", endpoint, *args], check=True, capture_output=True, text=True).stdout
    files = out.split("\n")[:-1]
    return files if files and len(files) < limit else None


def main() -> None:
    name = os.environ.get("GITHUB_EVENT_NAME", "")
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        files = changed_files(name, event, os.environ.get("GITHUB_REPOSITORY", ""))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Change detection unavailable; running every area.")
        files = None
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        for area, wanted in select(name, files).items():
            output.write(f"{area}={str(wanted).lower()}\n")
            print(f"{area}: {wanted}")


if __name__ == "__main__":
    main()
