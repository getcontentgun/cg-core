"""Who may do what: the session behind the cookie, and what every route of the API asks for."""

import hashlib
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, Request, Response

from app.config import Settings
from app.errors import ApiError
from app.store import OWNER, Membership, Store, open_store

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


@dataclass(frozen=True)
class Person:
    """An address that may sign in, as an admin, as the user of a tenant, or as both."""

    email: str
    is_admin: bool
    membership: Membership | None


def person_of(address: str, store: Store, config: Settings) -> Person | None:
    """What an address may do, None if it may not sign in at all. Asked before a code goes out, and
    again at every request. It has to take as long for one address as for any other."""
    membership = store.membership(address)
    is_admin = address in config.admins
    return Person(address, is_admin, membership) if is_admin or membership else None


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


def _signed_in(request: Request, store: OpenStore, config: Config, now: Now) -> Person:
    token = request.cookies.get(_cookie(request))
    address = None if token is None else store.session(_hash(token), now)
    person = None if address is None else person_of(address, store, config)
    if person is None:
        raise ApiError(401, "Unauthorized.")
    return person


SignedIn = Annotated[Person, Depends(_signed_in)]


# Whoever has signed in and may not do something gets a 403: a 401 sends the user interface back to
# the sign-in.
def _admin(person: SignedIn) -> str:
    """The address of an admin."""
    if not person.is_admin:
        raise ApiError(403, "Only an admin may do that.")
    return person.email


Admin = Annotated[str, Depends(_admin)]


def _member(person: SignedIn) -> Membership:
    if person.membership is None:
        raise ApiError(403, "Only a user of a tenant may do that.")
    return person.membership


Member = Annotated[Membership, Depends(_member)]


def _owner(member: Member) -> Membership:
    if member.role != OWNER:
        raise ApiError(403, "Only an owner may do that.")
    return member


Owner = Annotated[Membership, Depends(_owner)]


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
