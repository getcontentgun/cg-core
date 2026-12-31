import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.access import (
    Admin,
    Config,
    Now,
    OpenStore,
    begin_session,
    end_session,
    may_sign_in,
    never_stored,
    own_pages_only,
)
from app.rules import MAX_ADDRESS_LENGTH, mask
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


class Me(BaseModel):
    email: str


@router.post("/login")
async def start_login(
    body: Address, request: Request, background: BackgroundTasks, config: Config
) -> StartedLogin:
    """Sends a code to an address that may sign in. The answer is the same for every other."""
    address = checked_address(body.email)
    login = request.app.state.logins.start(address, allowed=may_sign_in(address, config))
    if login.code is not None:
        background.add_task(request.app.state.mailer.send_code, login)
    return StartedLogin(id=login.id, reference=login.reference)


@router.post("/login/code")
def finish_login(
    body: Code, request: Request, response: Response, store: OpenStore, now: Now
) -> Me:
    address = request.app.state.logins.check(body.id, body.code)
    begin_session(request, response, store, address, now)
    logger.info("%s has signed in.", mask(address))
    return Me(email=address)


@router.post("/logout")
def logout(request: Request, response: Response, store: OpenStore) -> dict[str, bool]:
    end_session(request, response, store)
    return {"ok": True}


@router.get("/me")
def me(admin: Admin) -> Me:
    return Me(email=admin)
