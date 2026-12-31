"""The user interface that Vite has built. In development Vite serves it itself."""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.config import ROOT_DIR

DIST_DIR = ROOT_DIR / "frontend" / "dist"
PAGE = "index.html"
# Vite puts a hash into the name of every file in here.
HASHED = "assets/"
HEADERS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# Only for the page: the icon has a style of its own, which a browser may hold against it.
POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
    "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
)


class Frontend(StaticFiles):
    """An address that is no file is a page of the user interface, which finds out itself what to
    show there."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or path.startswith(HASHED):
                raise
            path = PAGE
            response = await super().get_response(path, scope)
        kept = "public, max-age=31536000, immutable" if path.startswith(HASHED) else "no-cache"
        response.headers.update(HEADERS | {"Cache-Control": kept})
        if response.headers.get("Content-Type", "").startswith("text/html"):
            response.headers["Content-Security-Policy"] = POLICY
        return response


def add_frontend(app: FastAPI, folder: Path) -> None:
    """Comes after every other route, because it answers what none of them does."""

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT"], include_in_schema=False)
    async def unknown_route(path: str) -> None:
        raise HTTPException(404)

    if folder.is_dir():
        app.mount("/", Frontend(directory=folder, html=True))
