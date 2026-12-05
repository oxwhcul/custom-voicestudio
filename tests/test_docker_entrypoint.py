"""Docker startup preserves its stable defaults and explicit Uvicorn options."""

import pytest


def test_docker_entrypoint_uses_the_resolved_backend_port(monkeypatch) -> None:
    """The default launch and backend health resolver share OMNIVOICE_PORT."""
    from docker_entrypoint import uvicorn_arguments

    monkeypatch.setenv("OMNIVOICE_PORT", "4080")
    assert uvicorn_arguments([]) == [
        "-m",
        "uvicorn",
        "backend.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        "4080",
    ]


def test_docker_entrypoint_preserves_explicit_uvicorn_options(monkeypatch, tmp_path) -> None:
    """Options supplied after the image replace defaults and pass through intact."""
    import docker_entrypoint

    monkeypatch.setenv("OMNIVOICE_PORT", "3900")
    supplied = ["--host=127.0.0.1", "--port", "8080", "--workers", "2"]
    arguments = docker_entrypoint.uvicorn_arguments(supplied)
    assert arguments == ["-m", "uvicorn", "backend.main:app", *supplied]
    assert docker_entrypoint.effective_port(supplied) == 8080

    proc_root = tmp_path / "proc"
    process = proc_root / "23"
    process.mkdir(parents=True)
    command = [b"python3", b"-m", b"uvicorn", b"backend.main:app", b"--port", b"8080"]
    (process / "cmdline").write_bytes(b"\0".join(command) + b"\0")
    assert docker_entrypoint.serving_port(proc_root) == 8080


@pytest.mark.parametrize(
    ("env", "arguments", "refused"),
    [
        ({}, [], True),
        ({"OMNIVOICE_API_KEY": "  "}, [], True),
        ({"OMNIVOICE_API_KEY": "k" * 32}, [], False),
        ({"OMNIVOICE_ALLOW_UNAUTHENTICATED": "1"}, [], False),
        ({}, ["--host", "127.0.0.1"], False),
        ({}, ["--host=0.0.0.0"], True),
    ],
)
def test_serving_beyond_the_container_needs_a_key(monkeypatch, env, arguments, refused):
    import docker_entrypoint

    for name in ("OMNIVOICE_API_KEY", "OMNIVOICE_ALLOW_UNAUTHENTICATED", "OMNIVOICE_BIND_HOST"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    if refused:
        with pytest.raises(SystemExit, match="OMNIVOICE_API_KEY"):
            docker_entrypoint.require_api_key(arguments)
    else:
        docker_entrypoint.require_api_key(arguments)
