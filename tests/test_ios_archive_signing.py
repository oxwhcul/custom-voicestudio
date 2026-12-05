"""Archive signing reuses a configured private identity, never a fresh CI key."""
import base64
import importlib.util
import os
from pathlib import Path
import re
import subprocess

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("archive_signing", ROOT / "mobile/ios/scripts/archive_signing.py")
signing = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(signing)
TEAM = "ABCDEFGHIJ"
PASSWORD = "fixture-password"


@pytest.fixture(scope="module")
def identity(tmp_path_factory):
    directory = tmp_path_factory.mktemp("archive-identity")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", f"/CN=Apple Development: fixture/OU={TEAM}", "-keyout", str(directory / "key.pem"),
                    "-out", str(directory / "cert.pem")], check=True, capture_output=True)
    subprocess.run(["openssl", "pkcs12", "-export", "-inkey", str(directory / "key.pem"), "-in", str(directory / "cert.pem"),
                    "-out", str(directory / "identity.p12"), "-passout", "env:FIXTURE_P12_PASSWORD"],
                   check=True, capture_output=True, env={**os.environ, "FIXTURE_P12_PASSWORD": PASSWORD})
    return directory / "identity.p12"


def test_encrypted_archive_certificate_matches_team_and_has_fingerprint(identity):
    fingerprint = signing.certificate_identity(identity, PASSWORD, TEAM)
    assert len(fingerprint) == 40 and int(fingerprint, 16)


@pytest.mark.parametrize("team,password", [("KLMNOPQRST", PASSWORD), (TEAM, "wrong-password"), ("", PASSWORD)])
def test_wrong_team_or_password_is_rejected_before_keychain_import(identity, team, password):
    with pytest.raises((ValueError, RuntimeError)):
        signing.certificate_identity(identity, password, team)


@pytest.mark.parametrize("fail_import", [False, True])
def test_install_and_cleanup_preserve_other_keychains_and_remove_decoded_identity(identity, tmp_path, monkeypatch, capsys, fail_import):
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("IOS_ARCHIVE_CERTIFICATE", base64.b64encode(identity.read_bytes()).decode())
    monkeypatch.setenv("IOS_ARCHIVE_CERTIFICATE_PASSWORD", PASSWORD)
    monkeypatch.setenv("TEAM_ID", TEAM)
    actual = signing.command
    fingerprint = signing.certificate_identity(identity, PASSWORD, TEAM)
    calls = []

    def run(args, **kwargs):
        if args[0] != "security":
            return actual(args, **kwargs)
        calls.append(args)
        if args[1] == "list-keychains" and "-s" not in args:
            return b'    "/tmp/existing login.keychain-db"\n'
        if args[1] == "create-keychain":
            Path(args[-1]).touch()
        if args[1] == "delete-keychain":
            Path(args[-1]).unlink()
        if args[1] == "import" and fail_import:
            raise RuntimeError("fixture import failure")
        return fingerprint.encode() if args[1] == "find-identity" else b""

    monkeypatch.setattr(signing, "command", run)
    if fail_import:
        with pytest.raises(RuntimeError, match="fixture import failure"):
            signing.install()
    else:
        signing.install()
        signing.cleanup()
    assert not list(tmp_path.iterdir())
    assert ["security", "list-keychains", "-d", "user", "-s", "/tmp/existing login.keychain-db"] in calls
    assert any(call[1] == "delete-keychain" for call in calls)
    assert PASSWORD not in capsys.readouterr().out


def test_command_timeout_is_bounded_and_does_not_expose_signing_arguments(monkeypatch):
    def timeout(args, **kwargs):
        assert kwargs["timeout"] == 300
        raise subprocess.TimeoutExpired(args, kwargs["timeout"], output=b"fixture-private-output")

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(RuntimeError, match="^Signing operation timed out: security import$"):
        signing.command(["security", "import", "fixture.p12", "-P", "fixture-secret"])


def test_cleanup_deletes_private_keychain_even_when_search_list_restore_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    keychain, search_list = signing.paths()
    keychain.touch()
    decoded = keychain.with_suffix(".p12")
    decoded.write_bytes(b"fixture-private-identity")
    search_list.write_text('["/tmp/existing.keychain-db"]')

    def run(args, **kwargs):
        if args[1] == "list-keychains":
            raise RuntimeError("fixture restore failure")
        if args[1] == "delete-keychain":
            Path(args[-1]).unlink()
        return b""

    monkeypatch.setattr(signing, "command", run)
    with pytest.raises(RuntimeError, match="fixture restore failure"):
        signing.cleanup()
    assert not keychain.exists()
    assert not decoded.exists()


def test_cleanup_removes_decoded_identity_after_interrupted_install(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    keychain, _ = signing.paths()
    decoded = keychain.with_suffix(".p12")
    decoded.write_bytes(b"fixture-private-identity")
    signing.cleanup()
    assert not decoded.exists()
