"""Who may do what: the session behind the cookie, and what every route of the API asks for."""

import hashlib
import secrets
from collections.abc import Iterator
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request, Response

from app.config import Settings
from app.errors import ApiError
from app.store import Store, open_store

SESSION_SECONDS = 30 * 24 * 3600
LOCAL_HOSTS = ("127.0.0.1", "localhost")


async def _settings(request: Request) -> Settings:
    return request.app.state.settings


async def _now(request: Request) -> int:
    return int(request.app.state.clock())


Config = Annotated[Settings, Depends(_settings)]
Now = Annotated[int, Depends(_now)]


def _opened(config: Config) -> Iterator[Store]:
    store = open_store(config)
    try:
        yield store
    finally:
        store.close()


OpenStore = Annotated[Store, Depends(_opened)]


def may_sign_in(address: str, config: Settings) -> bool:
    """Asked before a code goes out, and again at every request."""
    return address in config.admins


def _is_local(request: Request) -> bool:
    return request.url.hostname in LOCAL_HOSTS


def _cookie(request: Request) -> str:
    """The name of the cookie. Browsers take one that starts with __Host- from this very host only,
    so no other host of the domain can put a session of its own in its place."""
    return "session" if _is_local(request) else "__Host-session"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def begin_session(
    request: Request, response: Response, store: Store, address: str, now: int
) -> None:
    """Signs an address in. The database only has the hash of what the cookie says."""
    token = secrets.token_urlsafe(32)
    store.start_session(_hash(token), address, now, now + SESSION_SECONDS)
    response.set_cookie(
        _cookie(request),
        token,
        max_age=SESSION_SECONDS,
        secure=not _is_local(request),
        httponly=True,
        samesite="lax",
    )


def end_session(request: Request, response: Response, store: Store) -> None:
    store.end_session(_hash(request.cookies.get(_cookie(request), "")))
    response.delete_cookie(
        _cookie(request), secure=not _is_local(request), httponly=True, samesite="lax"
    )


def _admin(request: Request, store: OpenStore, config: Config, now: Now) -> str:
    """The address of the admin who has signed in."""
    token = request.cookies.get(_cookie(request))
    address = None if token is None else store.session(_hash(token), now)
    if address is None or not may_sign_in(address, config):
        raise ApiError(401, "Unauthorized.")
    return address


Admin = Annotated[str, Depends(_admin)]


async def own_pages_only(request: Request) -> None:
    """Refuses what a page of another host sends with the cookie. SameSite=Lax does not stop the
    other hosts of the same domain."""
    if request.method in ("GET", "HEAD"):
        return
    origin = urlsplit(request.headers.get("Origin", "")).netloc
    if not origin or origin != request.headers.get("Host"):
        raise ApiError(403, "This request comes from another site.")


async def never_stored(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
