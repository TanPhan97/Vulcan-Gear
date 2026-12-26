"""Protects the local web server of an app: only pages of this computer may use its API.

The user interface talks to a FastAPI server on 127.0.0.1. Any web page that is open in the user's
browser can send requests to that server too, and by DNS rebinding even read the answers.
``protect(app)`` therefore refuses

* every request whose ``Host`` is not this computer (DNS rebinding), and
* requests to ``/api/`` that the browser marks as coming from another site (``Sec-Fetch-Site``,
  ``Origin``). Programs do not send these headers: MCP server, scripts and curl keep working.

It also has the browser ask for a newer version of every file before it uses its own copy;
otherwise the window could show the old pages after an update of the app.

Ports are not compared, because the Vite dev server forwards to the API from its own port.
The apps have no websockets, so only HTTP is checked.
The same file in Vulcan Instruct, Studio and Promap; change all copies together.
"""

from __future__ import annotations

import json
import logging
import mimetypes
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Python reads these from the Windows registry, where other programs sometimes leave a wrong type;
# a browser does not run a script that is served as text/plain and the window stays empty.
CONTENT_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
}


def _host(netloc: str) -> str:
    """Host name in "host:port" or "[::1]:port"; "" when there is none."""
    try:
        return urlsplit(f"//{netloc}").hostname or ""
    except ValueError:
        return ""


def refusal(path: str, headers: Mapping[str, str]) -> str:
    """Why this request must not be served, "" when it may. Header names in lower case."""
    if _host(headers.get("host", "")) not in LOCAL_HOSTS:
        return "Unknown host"
    if path.startswith("/api/"):
        if headers.get("sec-fetch-site", "none") == "cross-site":
            return "Request from another site"
        origin = headers.get("origin")
        if origin is not None and _host(origin.partition("://")[2]) not in LOCAL_HOSTS:
            return "Request from another site"
    return ""


class LocalOnly:
    """ASGI middleware around `refusal`. Another site cannot put the pages into a frame either."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        if why := refusal(scope["path"], headers):
            log.warning("refused %s %s: %s", scope["method"], scope["path"], why)
            body = json.dumps({"detail": why}).encode()
            head = [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ]
            await send({"type": "http.response.start", "status": 403, "headers": head})
            await send({"type": "http.response.body", "body": body})
            return

        async def with_rules(message: Any) -> None:
            if message["type"] == "http.response.start":
                head = [*message.get("headers", [])]
                head.append((b"content-security-policy", b"frame-ancestors 'self'"))
                if not any(k.lower() == b"cache-control" for k, _ in head):
                    head.append((b"cache-control", b"no-cache"))
                message = {**message, "headers": head}
            await send(message)

        await self.app(scope, receive, with_rules)


def protect(app: Any) -> None:
    """Call it after the other middleware of the FastAPI `app`, so that it runs first."""
    fix_content_types()
    app.add_middleware(LocalOnly)


def fix_content_types() -> None:
    for ext, kind in CONTENT_TYPES.items():
        mimetypes.add_type(kind, ext)
