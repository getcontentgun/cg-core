import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.access import (
    Config,
    Member,
    Now,
    OpenStore,
    Person,
    SignedIn,
    begin_session,
    end_session,
    never_stored,
    own_pages_only,
    person_of,
)
from app.config import Settings
from app.errors import Refusal
from app.rules import MAX_ADDRESS_LENGTH, mask
from app.store import API, Store
from app.tenants import checked_address

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", dependencies=[Depends(own_pages_only), Depends(never_stored)])


class Address(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=MAX_ADDRESS_LENGTH)


class StartedLogin(BaseModel):
    id: str
    reference: str


class Code(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    code: str = Field(max_length=32)


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)


class MyTenant(BaseModel):
    """The tenant of a user, as far as every page needs it."""

    name: str
    company: str
    role: str
    plan: str | None
    has_api: bool
    has_bundles: bool


class Me(BaseModel):
    """Who has signed in, and what the pages need besides."""

    email: str
    name: str
    is_admin: bool
    tenant: MyTenant | None
    contact: str
    help_video: str | None


def _me(person: Person, store: Store, config: Settings) -> Me:
    tenant = None
    if person.membership is not None:
        mine = store.tenant(person.membership.tenant)
        plan = None if mine.subscription is None else store.plan(mine.subscription.plan).title
        tenant = MyTenant(
            name=mine.name,
            company=mine.company,
            role=person.membership.role,
            plan=plan,
            has_api=API in mine.modules,
            has_bundles=bool(mine.brands),
        )
    return Me(
        email=person.email,
        name="" if person.membership is None else person.membership.name,
        is_admin=person.is_admin,
        tenant=tenant,
        contact=config.contact_email,
        help_video=config.help_video_url or None,
    )


# No coroutine: it asks the database, for any address the same.
@router.post("/login")
def start_login(
    body: Address, request: Request, background: BackgroundTasks, store: OpenStore, config: Config
) -> StartedLogin:
    """Sends a code to an address that may sign in. The answer is the same for every other."""
    address = checked_address(body.email)
    allowed = person_of(address, store, config) is not None
    login = request.app.state.logins.start(address, allowed=allowed)
    if login.code is not None:
        background.add_task(request.app.state.mailer.send_code, login)
    return StartedLogin(id=login.id, reference=login.reference)


@router.post("/login/code")
def finish_login(
    body: Code, request: Request, response: Response, store: OpenStore, config: Config, now: Now
) -> Me:
    address = request.app.state.logins.check(body.id, body.code)
    person = person_of(address, store, config)
    if person is None:
        raise Refusal("login_expired", "This address may not sign in any more.")
    begin_session(request, response, store, address, now)
    logger.info("%s has signed in.", mask(address))
    return _me(person, store, config)


@router.post("/logout")
def logout(request: Request, response: Response, store: OpenStore) -> dict[str, bool]:
    end_session(request, response, store)
    return {"ok": True}


@router.get("/me")
def me(person: SignedIn, store: OpenStore, config: Config) -> Me:
    return _me(person, store, config)


@router.put("/me")
def rename_me(body: Profile, member: Member, store: OpenStore, config: Config) -> Me:
    """The own name. The address is what somebody signs in with, so only an admin changes that."""
    store.rename_user(member.email, body.name)
    return _me(person_of(member.email, store, config), store, config)
