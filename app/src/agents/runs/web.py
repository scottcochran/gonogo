"""web.py: the api serves the built web app, with its headers (ADR 0032, 0038).

The web app is static files, built by Vite into web/dist and served from the
same origin as the api, so there is one release and no second host. Every
response, the api's own included, carries the headers in web/headers.json:
a Content-Security-Policy that allows nothing inline and nothing from
another origin, no referrer, and no framing. The web app's browser checks
run under the same file, so what is tested is what is sent.

Files Vite names by their hash may be cached for a year; everything else,
index.html above all, is checked with the server on each load. When
web/dist does not exist the api runs without the app.
"""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HASHED = "/assets/"
FOREVER = "public, max-age=31536000, immutable"
CHECK = "no-cache"


def headers(web: Path) -> dict[str, str]:
    """The headers every response carries."""
    found = json.loads((web / "headers.json").read_text(encoding="utf-8"))
    if not isinstance(found, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in found.items()):
        raise ValueError("web/headers.json must map header names to values")
    return found


class Headers:
    """ASGI middleware that adds the headers to every HTTP response. Plain
    ASGI, so a streamed response, such as a run's events, passes through
    as it is."""

    def __init__(self, app: ASGIApp, sent: dict[str, str]) -> None:
        self.app = app
        self.sent = [(name.lower().encode("latin-1"), value.encode("latin-1")) for name, value in sent.items()]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]

        async def sending(message: Message) -> None:
            if message["type"] == "http.response.start":
                given = [(name, value) for name, value in message.get("headers", []) if name != b"cache-control"]
                kept = [(name, value) for name, value in message.get("headers", []) if name == b"cache-control"]
                if path.startswith(HASHED):
                    kept = [(b"cache-control", FOREVER.encode())]
                elif not kept:
                    kept = [(b"cache-control", CHECK.encode())]
                message["headers"] = given + kept + self.sent
            await send(message)

        await self.app(scope, receive, sending)


def serve_web(api: FastAPI, web: Path) -> bool:
    """Send the headers on every response, and serve web/dist when it has
    been built. Says whether the app is served."""
    api.add_middleware(Headers, sent=headers(web))
    dist = web / "dist"
    if not (dist / "index.html").is_file():
        return False
    api.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return True
