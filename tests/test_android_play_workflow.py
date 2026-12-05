from pathlib import Path
import os
import shutil
import subprocess
import zipfile
import xml.etree.ElementTree as ET

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "android-play-internal.yml"
GRADLE = ROOT / "mobile" / "android" / "app" / "build.gradle.kts"


@pytest.mark.parametrize("feature", ["camera", "camera.any", "camera.autofocus", "microphone"])
def test_play_does_not_require_optional_recording_or_qr_hardware(feature):
    """Text speech, imported media and manual pairing work without capture hardware."""
    android = "{http://schemas.android.com/apk/res/android}"
    manifest = ET.parse(ROOT / "mobile/android/app/src/main/AndroidManifest.xml").getroot()
    features = {node.get(android + "name"): node.get(android + "required")
                for node in manifest.findall("uses-feature")}
    assert features.get("android.hardware." + feature) == "false", (
        "Camera permission also implies rear camera/autofocus; explicitly opt out of Play filtering"
    )


def load(path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


@pytest.fixture(scope="module")
def signed_bundle_fixtures(tmp_path_factory):
    """Build real signed archives, including a second trusted co-signer."""
    if not all(shutil.which(command) for command in ("keytool", "jarsigner")):
        pytest.skip("JDK signing tools are required")
    root = tmp_path_factory.mktemp("play-bundle-signatures")
    for name, subject in (("upload", "Play upload fixture"), ("debug", "Android Debug"), ("other", "Other upload fixture")):
        subprocess.run([
            "keytool", "-genkeypair", "-keystore", str(root / f"{name}.jks"),
            "-storepass", "fixture-password", "-keypass", "fixture-password",
            "-alias", "upload", "-keyalg", "RSA", "-keysize", "2048",
            "-validity", "10000", "-dname", f"CN={subject}",
        ], check=True, capture_output=True)
    unsigned = root / "unsigned.aab"
    with zipfile.ZipFile(unsigned, "w") as bundle:
        bundle.writestr("base/manifest/AndroidManifest.xml", "fixture manifest")
    for name in ("upload", "debug", "other"):
        bundle = root / f"{name}.aab"
        shutil.copyfile(unsigned, bundle)
        subprocess.run([
            "jarsigner", "-keystore", str(root / f"{name}.jks"),
            "-storepass", "fixture-password", str(bundle), "upload",
        ], check=True, capture_output=True)
    cosigned = root / "cosigned.aab"
    shutil.copyfile(root / "upload.aab", cosigned)
    subprocess.run([
        "jarsigner", "-keystore", str(root / "other.jks"), "-storepass", "fixture-password",
        "-sigfile", "OTHER", str(cosigned), "upload",
    ], check=True, capture_output=True)
    subprocess.run([
        "keytool", "-exportcert", "-keystore", str(root / "other.jks"), "-storepass", "fixture-password",
        "-alias", "upload", "-file", str(root / "other.cer"),
    ], check=True, capture_output=True)
    shutil.copyfile(root / "upload.jks", root / "extra-trusted.jks")
    subprocess.run([
        "keytool", "-importcert", "-noprompt", "-keystore", str(root / "extra-trusted.jks"),
        "-storepass", "fixture-password", "-alias", "extra", "-file", str(root / "other.cer"),
    ], check=True, capture_output=True)
    return root


def test_build_numbers_advance_across_workflows_and_reruns(monkeypatch):
    import runpy

    code = runpy.run_path(str(ROOT / "scripts/android_version_code.py"))["version_code"]
    monkeypatch.setenv("GITHUB_RUN_NUMBER", "9000")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "9")
    monkeypatch.setattr("time.time", lambda: 1_792_771_200)
    first = code()
    monkeypatch.setenv("GITHUB_RUN_NUMBER", "1")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setattr("time.time", lambda: 1_792_771_260)
    assert code() == first + 1
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "10")
    monkeypatch.setattr("time.time", lambda: 1_792_771_320)
    assert code() == first + 2


def test_build_numbers_stay_far_below_plays_limit():
    # Play refuses a first upload whose code jumps toward 2.1e9; seconds gave ~2.1e8 in 2026.
    import runpy

    code = runpy.run_path(str(ROOT / "scripts/android_version_code.py"))["version_code"]
    assert code(1_792_771_200) < 5_000_000  # 2026-10-23
    assert code(2_524_608_000) < 20_000_000  # 2050-01-01


@pytest.mark.parametrize(("minutes", "accepted"), [(0, False), (1, True), (2_100_000_000, True), (2_100_000_001, False)])
def test_build_number_bounds(minutes, accepted):
    import runpy

    module = runpy.run_path(str(ROOT / "scripts/android_version_code.py"))
    if accepted:
        assert module["version_code"](module["EPOCH"] + minutes * 60) == minutes
    else:
        with pytest.raises(ValueError):
            module["version_code"](module["EPOCH"] + minutes * 60)


def test_gradle_signs_release_only_with_the_upload_key_and_parses_beta_versions():
    source = GRADLE.read_text(encoding="utf-8")
    assert 'Regex("""(\\d+)\\.(\\d+)\\.(\\d+)(?:-beta\\.\\d+)?""")' in source
    assert 'appVersion.split(".")' not in source
    assert "if (uploadKeystore != null)" in source
    assert 'environmentVariable("VOICESTUDIO_ANDROID_VERSION_CODE")' in source


def test_mobile_ci_configures_a_beta_version():
    steps = load(ROOT / ".github/actions/linux-checks/action.yml")["runs"]["steps"]
    step = next(step for step in steps if step.get("name") == "Beta version configures (Linux)")
    assert "-beta.1" in step["run"] and ":app:printAppVersion" in step["run"]
