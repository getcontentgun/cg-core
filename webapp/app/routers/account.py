"""What the owner of a tenant sees and changes about it. The admin has the same in tenants.py."""

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import payments, tenants
from app.access import Config, Now, OpenStore, Owner, never_stored, own_pages_only
from app.errors import Refusal
from app.routers.tenants import Billing
from app.rules import mask
from app.store import BillingAddress, Membership, Plan, Store, Subscription, User
from app.stripe import Declined

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/account", dependencies=[Depends(own_pages_only), Depends(never_stored)]
)


class Account(BaseModel):
    """The team, the plan and the billing address of the own tenant."""

    company: str
    users: list[User]
    domains: list[str]
    bundles: list[str]
    plan: Plan | None
    subscription: Subscription | None
    billing: BillingAddress | None


def _account(store: Store, owner: Membership) -> Account:
    tenant = store.tenant(owner.tenant)
    subscription = tenant.subscription
    return Account(
        company=tenant.company,
        users=list(tenant.users),
        domains=list(tenant.domains),
        bundles=[brand.bundle for brand in tenant.brands],
        plan=None if subscription is None else store.plan(subscription.plan),
        subscription=subscription,
        billing=tenant.billing,
    )


@router.get("")
def show_account(owner: Owner, store: OpenStore) -> Account:
    return _account(store, owner)


@router.put("/billing")
def change_billing(
    body: Billing, owner: Owner, store: OpenStore, config: Config, now: Now
) -> Account:
    before = store.tenant(owner.tenant).billing
    address = tenants.billing_address(before, body.model_dump(), now=now, by=owner.email)
    try:
        payments.bill(owner.tenant, address, store, config)
    except Declined as error:
        # Nothing that an owner could do something about, so it is for the admin to read.
        logger.error("Could not change the billing address of tenant=%s: %s", owner.tenant, error)
        raise Refusal("no_stripe", "The billing address could not be stored.") from None
    logger.info("change_billing tenant=%s by %s", owner.tenant, mask(owner.email))
    return _account(store, owner)
