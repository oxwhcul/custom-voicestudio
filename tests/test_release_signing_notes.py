"""Release notes describe the signing each platform leg measured (v0.5.7-beta.1 follow-up)."""

import importlib.util
import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_signing_notes", ROOT / "scripts/release_signing_notes.py")
notes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notes)


def write(tmp_path, platform, arch, status):
    (tmp_path / f"signing-{platform}-{arch}.json").write_text(
        json.dumps({"platform": platform, "arch": arch, "status": status})
    )


def write_android_report(reports, apk, *, status="signed", rehearsal=False):
    (reports / "signing-android-universal.json").write_text(json.dumps({
        "platform": "android", "arch": "universal", "status": status,
        "rehearsal": rehearsal, "apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
    }), encoding="utf-8")


def test_rehearsal_phone_row_does_not_claim_release_signing_without_measurement(tmp_path):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    (assets / "VoiceStudio-1.2.3-android.apk").write_bytes(b"owned unsigned rehearsal fixture")
    text = notes.render(reports, rehearsal=True, assets=assets, base_url="https://example.invalid")
    row = next(line for line in text.splitlines() if line.startswith("| Android |"))
    assert "signing unverified" in row and "rehearsal" in row.lower()
    assert "✅" not in row and "Signed APK" not in row and "Unsigned" not in row


@pytest.mark.parametrize("aab_present", [False, True])
def test_phone_row_without_an_apk_never_claims_an_apk_signature(tmp_path, aab_present):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    if aab_present:
        (assets / "VoiceStudio-1.2.3-android.aab").write_bytes(b"owned bundle fixture")
    row = next(line for line in notes.render(reports, assets=assets).splitlines()
               if line.startswith("| Android |"))
    assert "✅" not in row and "Signed APK" not in row


def test_tagged_phone_claim_requires_a_digest_bound_android_report(tmp_path):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    (assets / "VoiceStudio-1.2.3-android.apk").write_bytes(b"filename is not signing proof")
    with pytest.raises(ValueError, match="Android signing report"):
        notes.render(reports, assets=assets)


def test_android_signature_report_must_match_the_supplied_apk(tmp_path):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    (assets / "VoiceStudio-1.2.3-android.apk").write_bytes(b"owned replacement fixture")
    (reports / "signing-android-universal.json").write_text(json.dumps({
        "platform": "android", "arch": "universal", "status": "signed",
        "rehearsal": False, "apk_sha256": "0" * 64,
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="APK checksum"):
        notes.render(reports, assets=assets)


def test_table_lists_each_platform_with_its_measured_status(tmp_path):
    write(tmp_path, "linux", "x64", "not-applicable")
    write(tmp_path, "win32", "x64", "unsigned")
    write(tmp_path, "darwin", "arm64", "notarized")
    write(tmp_path, "darwin", "x64", "adhoc")
    text = notes.render(tmp_path)
    rows = [line for line in text.splitlines() if line.startswith("| ") and "Platform" not in line]
    assert [row.split(" | ")[0] for row in rows] == [
        "| Windows x64", "| macOS Apple Silicon", "| macOS Intel", "| Linux x64", "| Android", "| iPhone",
    ]
    assert "SmartScreen" in rows[0]
    assert "✅ Signed with Developer ID and notarized" in rows[1]
    assert rows[2].count("⚠️") == 1 and "shell installer" in rows[2]
    assert "No APK supplied" in rows[4] and "own Apple ID" in rows[5]
    assert "### Download" in text and "| Platform | Download | Signing |" in text


def test_one_table_links_every_download_present_and_marks_missing_ones(tmp_path):
    """Owner, 2026-11-12: downloads, signing and phones merge into one table that opens the notes."""
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    for platform, arch, status in [("win32", "x64", "unsigned"), ("win32", "arm64", "unsigned"),
                                   ("darwin", "arm64", "notarized"), ("darwin", "x64", "notarized"),
                                   ("linux", "x64", "not-applicable")]:
        write(reports, platform, arch, status)
    for name in ["win-x64.exe", "win-x64.exe.blockmap", "win-arm64.exe", "mac-arm64.dmg", "mac-x64.dmg",
                 "linux-x64.AppImage", "android.apk", "android.aab", "ios-unsigned.ipa"]:
        (assets / f"VoiceStudio-1.2.3-{name}").write_text("x")
    write_android_report(reports, assets / "VoiceStudio-1.2.3-android.apk")
    base = "https://github.com/o/r/releases/download/v1.2.3"
    text = notes.render(reports, assets=assets, base_url=base)
    rows = {line.split(" | ")[0][2:]: line for line in text.splitlines() if line.startswith("| ") and "Platform" not in line}
    assert list(rows) == ["Windows x64", "Windows ARM64 (experimental)", "macOS Apple Silicon", "macOS Intel",
                          "Linux x64", "Android", "iPhone"]
    assert f"[Installer]({base}/VoiceStudio-1.2.3-win-x64.exe) |" in rows["Windows x64"]
    assert f"[DMG]({base}/VoiceStudio-1.2.3-mac-x64.dmg)" in rows["macOS Intel"]
    # The .deb is missing: only the AppImage is linked, never a dead link.
    assert f"[AppImage]({base}/VoiceStudio-1.2.3-linux-x64.AppImage) |" in rows["Linux x64"] and "deb" not in rows["Linux x64"]
    assert f"[APK]({base}/VoiceStudio-1.2.3-android.apk) · [AAB]({base}/VoiceStudio-1.2.3-android.aab)" in rows["Android"]
    assert f"[Unsigned IPA]({base}/VoiceStudio-1.2.3-ios-unsigned.ipa)" in rows["iPhone"]
    assert "Installer signing" not in text and "Phone downloads" not in text


@pytest.mark.parametrize("rehearsal,status,caption,accepted", [
    (False, "signed", "✅ Signed APK (signature verified)", True),
    (False, "unsigned", "Unsigned Android APK", False),
    (True, "unsigned", "Unsigned rehearsal APK", True),
    (False, "unverified", "Unverified Android APK", False),
    (True, "unverified", "signing unverified", True),
    (True, "signed", "not release-signing proof", True),
])
def test_phone_caption_uses_the_verified_apk_report(tmp_path, rehearsal, status, caption, accepted):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    apk = assets / "VoiceStudio-1.2.3-android.apk"
    apk.write_bytes(b"owned measured APK fixture")
    (assets / "VoiceStudio-1.2.3-android.aab").write_bytes(b"separate unverified AAB")
    write_android_report(reports, apk, status=status, rehearsal=rehearsal)
    if not accepted:
        with pytest.raises(ValueError, match=caption):
            notes.render(reports, assets=assets, rehearsal=rehearsal)
        return
    row = next(line for line in notes.render(reports, assets=assets, rehearsal=rehearsal).splitlines()
               if line.startswith("| Android |"))
    assert caption in row
    assert "AAB signature verified" not in row
    if rehearsal:
        assert "✅" not in row


def test_phone_report_cannot_verify_a_second_apk_or_another_mode(tmp_path):
    reports, assets = tmp_path / "reports", tmp_path / "assets"
    reports.mkdir()
    assets.mkdir()
    write(reports, "linux", "x64", "not-applicable")
    apk = assets / "VoiceStudio-1.2.3-android.apk"
    apk.write_bytes(b"owned APK fixture")
    write_android_report(reports, apk, rehearsal=True)
    with pytest.raises(ValueError, match="mode"):
        notes.render(reports, assets=assets)
    (assets / "VoiceStudio-9.9.9-android.apk").write_bytes(b"unreported extra APK")
    with pytest.raises(ValueError, match="exactly one Android APK"):
        notes.render(reports, assets=assets, rehearsal=True)


def test_a_platform_with_no_file_shows_a_dash(tmp_path):
    write(tmp_path, "linux", "x64", "not-applicable")
    rows = [line for line in notes.render(tmp_path).splitlines() if line.startswith("| Linux x64")]
    assert rows == ["| Linux x64 | — | — Linux packages are not code-signed |"]


@pytest.mark.parametrize("platform,arch,status", [("darwin", "arm64", "signed-ish"), ("plan9", "x64", "signed")])
def test_unknown_reports_fail_instead_of_rendering(tmp_path, platform, arch, status):
    write(tmp_path, platform, arch, status)
    with pytest.raises(ValueError):
        notes.render(tmp_path)


def test_missing_reports_fail(tmp_path):
    with pytest.raises(ValueError):
        notes.render(tmp_path)


def load_workflow():
    return yaml.load((ROOT / ".github/workflows/electron-release.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_rehearsal_without_desktop_reports_still_lists_the_phones(tmp_path):
    """Every desktop leg failed in a rehearsal, but the phone builds still get their rows (#4037 review)."""
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "VoiceStudio-1.2.3-android.apk").write_text("x")
    text = notes.render(tmp_path / "reports", rehearsal=True, assets=assets, base_url="https://x/d")
    assert "No package leg reported its signing." in text
    assert "| Android | [APK](https://x/d/VoiceStudio-1.2.3-android.apk) |" in text and "| iPhone | — |" in text
    assert "| Windows x64 |" not in text


def test_an_older_tags_own_download_table_is_dropped(tmp_path):
    """Rebuilding an older tag must not show two download tables (#4037 review)."""
    section = (
        "**Headline.** The release.\n\n**Download**\n\n| Platform | Installer |\n| --- | --- |\n"
        "| Windows x64 | [Installer](https://example.test/a.exe) |\n\n**Highlights**\n\n- One\n"
    )
    out = notes.without_own_download_table(section)
    assert out == "**Headline.** The release.\n\n**Highlights**\n\n- One\n"
    # Notes without one are unchanged, tables elsewhere included.
    other = "**Highlights**\n\n- One\n\n| a | b |\n|---|---|\n"
    assert notes.without_own_download_table(other) == other
