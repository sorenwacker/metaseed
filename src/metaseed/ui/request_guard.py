"""Answer only requests addressed to the web interface, from its own pages.

The interface has no sign-in and acts with the credentials in the user's
settings, so "who can send it a request" is its whole access control. A web
page in another tab can send one (a form posted to ``127.0.0.1:8080``), and a
page whose own name has been made to resolve to the user's machine (DNS
rebinding) can also read the answers. Two checks close both, the rule the MCP
SDK applies to its own HTTP transport:

- the ``Host`` header must name the interface: a loopback name, or one the
  deployment lists in ``METASEED_UI_ALLOWED_HOSTS``;
- a state-changing request or a WebSocket handshake that carries an
  ``Origin`` must come from the interface's own origin.

See docs/api/cli.md, *ui*.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]"})
ALLOWED_HOSTS_VARIABLE = "METASEED_UI_ALLOWED_HOSTS"
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def allowed_hosts() -> frozenset[str]:
    """The host names the interface answers, read per request.

    Read per request rather than at construction, so the module-level app
    that uvicorn imports follows ``metaseed ui --host``, which sets the
    variable before serving.
    """
    listed = os.environ.get(ALLOWED_HOSTS_VARIABLE, "")
    extra = {name.strip().lower() for name in listed.split(",") if name.strip()}
    return LOOPBACK_HOSTS | extra


def host_name(host_header: str) -> str:
    """The name in a ``Host`` header, without its port; IPv6 keeps its brackets."""
    host = host_header.strip().lower()
    if host.startswith("["):
        return host[: host.find("]") + 1] if "]" in host else host
    return host.rsplit(":", 1)[0] if ":" in host else host


class LocalRequestGuard:
    """ASGI middleware refusing foreign hosts (400) and cross-site writes (403)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {
            k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]
        }
        host = headers.get("host", "")
        if host_name(host) not in allowed_hosts():
            await self._refuse(scope, receive, send, 400, "Unknown host")
            return
        origin = headers.get("origin")
        checks_origin = (
            scope["type"] == "websocket" or scope["method"] in _UNSAFE_METHODS
        )
        if checks_origin and origin is not None and origin != _own_origin(scope, host):
            await self._refuse(scope, receive, send, 403, "Cross-site request refused")
            return
        await self.app(scope, receive, send)

    @staticmethod
    async def _refuse(
        scope: Scope, receive: Receive, send: Send, status: int, text: str
    ) -> None:
        if scope["type"] == "websocket":
            # Closing before accepting refuses the handshake (HTTP 403).
            await send({"type": "websocket.close", "code": 1008})
            return
        from starlette.responses import PlainTextResponse

        await PlainTextResponse(text, status_code=status)(scope, receive, send)


def _own_origin(scope: Scope, host: str) -> str:
    scheme = {"ws": "http", "wss": "https"}.get(
        scope.get("scheme", "http"), scope.get("scheme", "http")
    )
    return f"{scheme}://{host}"
