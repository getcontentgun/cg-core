"""The link on which a customer enters how it pays, for the admin, and the address that Stripe calls
when something has happened."""

import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from pydantic import BaseModel

from app import payments, stripe
from app.access import Config, Now, OpenStore, never_stored, own_pages_only
from app.errors import ApiError, Refusal
from app.routers.tenants import Context, TenantView

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/tenants", dependencies=[Depends(own_pages_only), Depends(never_stored)]
)
# Stripe has no session and comes from no page. Its signature says who it is.
messages = APIRouter()


class NewLink(BaseModel):
    """The link on which a customer enters how it pays. Making another one ends it."""

    tenant: TenantView
    url: str
    expires_at: int


@router.post("/{name}/checkout")
def make_link(name: str, context: Context) -> NewLink:
    link = payments.checkout(name, context.store, context.config, now=context.now)
    return NewLink(tenant=context.changed(name), url=link.url, expires_at=link.expires_at)


async def _content(request: Request) -> bytes:
    """The body as it came, because that is what the signature is for."""
    return await request.body()


@messages.post("/webhooks/stripe", include_in_schema=False)
def receive(
    request: Request,
    content: Annotated[bytes, Depends(_content)],
    config: Config,
    now: Now,
    store: OpenStore,
    later: BackgroundTasks,
    signature: Annotated[str, Header(alias="Stripe-Signature")] = "",
) -> dict[str, bool]:
    """Takes a message of Stripe for the hint that something has happened to a customer, and asks
    Stripe what. So it does no harm if one comes twice, or an older one after a newer one."""
    if not config.stripe_webhook_secret:
        raise ApiError(404, "Not found.")
    message = stripe.verified(content, signature, config.stripe_webhook_secret, now)
    if message["object"] != "event":
        raise ApiError(400, "This message is a thin one. Set the payload format to Snapshot.")
    tenant = store.tenant_at_stripe(message["data"]["object"].get("customer"))
    if tenant is None or message["livemode"] != config.stripe_is_live:
        return {"ok": True}
    try:
        before, after = payments.read(tenant.name, store, config, now=now)
    except Refusal as error:
        # Stripe sends the message again later.
        logger.warning("Could not ask Stripe about tenant=%s: %s", tenant.name, error)
        raise ApiError(503, "Service unavailable.") from None
    logger.info("stripe tenant=%s payment=%s", tenant.name, after.state)
    if after.state != before.state and after.state in payments.NEEDS_THE_ADMIN:
        later.add_task(request.app.state.mailer.send_payment, tenant, after)
    return {"ok": True}
