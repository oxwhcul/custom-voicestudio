"""A proxied request must not inherit loopback's administrator rights."""
from __future__ import annotations

import asyncio

import pytest

from core.proxy_guard import DISTRUST_LOOPBACK_ENV, PROXIED_CLIENT, ProxyGuardMiddleware


def _peer_seen(host, headers=(), kind="http"):
    seen = {}

    async def app(scope, receive, send):
        seen["host"] = scope["client"][0]

    scope = {"type": kind, "client": (host, 5000), "headers": list(headers)}
    asyncio.run(ProxyGuardMiddleware(app)(scope, None, None))
    return seen["host"]


def test_direct_loopback_keeps_its_address(monkeypatch):
    monkeypatch.delenv(DISTRUST_LOOPBACK_ENV, raising=False)
    assert _peer_seen("127.0.0.1") == "127.0.0.1"


@pytest.mark.parametrize("kind", ["http", "websocket"])
@pytest.mark.parametrize("header", [b"x-forwarded-host", b"x-real-ip", b"cf-connecting-ip", b"via"])
def test_proxied_loopback_loses_trust(monkeypatch, header, kind):
    monkeypatch.delenv(DISTRUST_LOOPBACK_ENV, raising=False)
    assert _peer_seen("::1", [(header, b"x")], kind) == PROXIED_CLIENT


def test_opt_in_distrusts_headerless_loopback(monkeypatch):
    monkeypatch.setenv(DISTRUST_LOOPBACK_ENV, "1")
    assert _peer_seen("127.0.0.1") == PROXIED_CLIENT


def test_remote_peers_are_untouched():
    assert _peer_seen("10.0.0.2", [(b"via", b"x")]) == "10.0.0.2"
