"""Withdraw loopback trust from requests that reached us through a proxy.

A loopback peer gets administrator and native-filesystem rights. A reverse
proxy or tunnel on this machine is also a loopback peer, so its remote visitors
would inherit them. Uvicorn already replaces the peer with the real client when
the proxy sends ``X-Forwarded-For``; this covers proxies that mark the request
some other way. Every gate reads ``scope["client"]``, so replacing it here, in
the outermost middleware, applies to all of them.

A proxy that adds no header at all cannot be detected. Set
``OMNIVOICE_DISTRUST_LOOPBACK=1`` for such a deployment: loopback callers then
need the API key like everyone else.
"""
from __future__ import annotations

import os

from core.auth import is_loopback

DISTRUST_LOOPBACK_ENV = "OMNIVOICE_DISTRUST_LOOPBACK"
#: Stands in for the peer address. Not an IP, so no gate or CIDR can match it.
PROXIED_CLIENT = "proxied.invalid"
_PROXY_HEADERS = frozenset({
    b"forwarded",
    b"x-forwarded-for",
    b"x-forwarded-host",
    b"x-forwarded-proto",
    b"x-real-ip",
    b"cf-connecting-ip",
    b"true-client-ip",
    b"via",
})
_TRUTHY = frozenset({"1", "true", "yes", "on"})


class ProxyGuardMiddleware:
    """Pure ASGI, so streaming bodies pass through untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        client = scope.get("client")
        if scope["type"] in ("http", "websocket") and client and is_loopback(client[0]):
            distrust = os.environ.get(DISTRUST_LOOPBACK_ENV, "").strip().lower() in _TRUTHY
            if distrust or any(
                name.lower() in _PROXY_HEADERS for name, _ in scope.get("headers") or ()
            ):
                scope = {**scope, "client": (PROXIED_CLIENT, client[1])}
        await self.app(scope, receive, send)
