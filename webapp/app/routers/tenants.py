"""The tenants, for the admin. The routes call the same functions as the commands on the console.
They are no coroutines, because a change that the other services have to load takes seconds: each
request runs in a thread, with a connection to the database of its own."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from app import assets, payments, tenants
from app.access import Admin, Config, Now, OpenStore, never_stored, own_pages_only
from app.errors import Refusal
from app.payments import Payment
from app.rules import MAX_ADDRESS_LENGTH, mask
from app.store import API, BillingAddress, Change, Subscription, Tenant, User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/tenants", dependencies=[Depends(own_pages_only), Depends(never_stored)]
)

Module = Literal["publish", "transcribe", "api"]
Name = Annotated[str, Field(max_length=100)]
Text = Annotated[str, Field(max_length=200)]
Address = Annotated[str, Field(max_length=MAX_ADDRESS_LENGTH)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TenantView(BaseModel):
    """A tenant as the user interface shows it. The hashes of its keys stay here. Without Stripe
    there is no payment to show."""

    name: str
    company: str
    status: Literal["active", "locked", "no bundle"]
    modules: list[Module]
    bundles: list[str]
    default_template: str | None
    users: list[User]
    domains: list[str]
    has_key: bool
    subscription: Subscription | None
    billing: BillingAddress | None
    payment: Payment | None


class Agreement(Input):
    """A plan with what was agreed on it."""

    plan: Name
    period: Literal["month", "year"]
    price_cents: int = Field(ge=0, le=100_000_000)
    starts_on: str = Field(max_length=10)
    free_months: int = Field(ge=0, le=120)
    ends_on: str | None = Field(default=None, max_length=10)


class NewTenant(Input):
    name: Name
    company: Text = Field(min_length=1)
    owner_name: Text
    owner_email: Address
    agreement: Agreement
    modules: list[Module]


class Company(Input):
    company: Text = Field(min_length=1)


class Bundles(Input):
    bundles: list[Name] = Field(min_length=1, max_length=200)
    default_template: Text


class Switch(Input):
    on: bool


class Lock(Input):
    locked: bool


class NewUser(Input):
    email: Address
    name: Text


class ChangedUser(Input):
    """A user under the address so far, with the one from now on."""

    email: Address
    new_email: Address
    name: Text


class FormerUser(Input):
    email: Address


class Billing(Input):
    company: Text
    addition: Text
    street: Text
    zip: Text
    city: Text
    country: Text
    vat_id: Text
    email: Address


class NewKey(BaseModel):
    """The only answer that ever has an API key in it. Without the module there is none."""

    tenant: TenantView
    key: str | None


class _Context:
    """What a route needs to change a tenant: the database, the settings and who has signed in."""

    def __init__(self, request: Request, admin: Admin, store: OpenStore, config: Config, now: Now):
        self.admin = admin
        self.store = store
        self.config = config
        self.now = now
        self._route = request.scope["route"].name

    def make(self, name: str, change: Change) -> TenantView:
        """Carries out a change that the other services have to learn about."""
        try:
            tenants.make(change, self.store, self.config)
        except Refusal:
            raise
        except RuntimeError as error:
            raise Refusal("not_made", str(error)) from None
        return self.changed(name)

    def changed(self, name: str) -> TenantView:
        """The tenant after a change, which gets a line in the log."""
        logger.info("%s tenant=%s by %s", self._route, name, mask(self.admin))
        return self.view_of(self.store.tenant(name))

    def view_of(self, tenant: Tenant) -> TenantView:
        return TenantView(
            name=tenant.name,
            company=tenant.company,
            status=tenants.status_of(tenant),
            modules=sorted(tenant.modules),
            bundles=[brand.bundle for brand in tenant.brands],
            default_template=tenant.default_template,
            users=list(tenant.users),
            domains=list(tenant.domains),
            has_key=bool(tenant.api_keys),
            subscription=tenant.subscription,
            billing=tenant.billing,
            payment=payments.payment_of(tenant, self.config, tenants.local_day(self.now)),
        )

    def agreed(self, body: Agreement, before: Subscription | None = None) -> Subscription:
        return tenants.agreed(
            self.store.plan(body.plan),
            before,
            today=tenants.local_day(self.now),
            period=body.period,
            price_cents=body.price_cents,
            starts_on=body.starts_on,
            free_months=body.free_months,
            ends_on=body.ends_on or "",
        )


Context = Annotated[_Context, Depends()]


@router.get("")
def list_tenants(context: Context) -> list[TenantView]:
    return [context.view_of(tenant) for tenant in context.store.tenants()]


@router.post("")
def add_tenant(body: NewTenant, context: Context) -> NewKey:
    key, key_hash = tenants.new_key() if API in body.modules else (None, None)
    change = tenants.add(
        body.name,
        now=context.now,
        company=body.company,
        emails=[body.owner_email],
        owner_name=body.owner_name,
        modules=body.modules,
        key_hash=key_hash,
        subscription=context.agreed(body.agreement),
    )
    return NewKey(tenant=context.make(body.name, change), key=key)


@router.get("/{name}")
def show_tenant(name: str, context: Context) -> TenantView:
    return context.view_of(context.store.tenant(name))


@router.put("/{name}/company")
def rename_company(name: str, body: Company, context: Context) -> TenantView:
    context.store.rename_company(name, body.company)
    return context.changed(name)


@router.get("/{name}/bundles")
def list_bundles(name: str, context: Context) -> list[assets.Bundle]:
    """Every bundle that the tenant can be given."""
    return assets.bundles_of(context.store.tenant(name).name, context.config)


@router.put("/{name}/bundles")
def restrict(name: str, body: Bundles, context: Context) -> TenantView:
    return context.make(name, tenants.restrict(name, body.bundles, body.default_template))


@router.put("/{name}/modules/{module}")
def switch(name: str, module: Module, body: Switch, context: Context) -> TenantView:
    return context.make(name, tenants.switch(name, module, body.on))


@router.put("/{name}/lock")
def lock(name: str, body: Lock, context: Context) -> TenantView:
    change = tenants.lock(name, now=context.now) if body.locked else tenants.unlock(name)
    return context.make(name, change)


@router.post("/{name}/key")
def replace_key(name: str, context: Context) -> NewKey:
    key, key_hash = tenants.new_key()
    tenant = context.make(name, tenants.replace_keys(name, key_hash, now=context.now))
    return NewKey(tenant=tenant, key=key)


@router.post("/{name}/users")
def add_user(name: str, body: NewUser, context: Context) -> TenantView:
    change = tenants.add_user(name, body.email, now=context.now, name=body.name, within_plan=True)
    return context.make(name, change)


# Neither PUT nor DELETE with the address in the path: paths end up in logs.
@router.post("/{name}/users/change")
def change_user(name: str, body: ChangedUser, context: Context) -> TenantView:
    change = tenants.change_user(name, body.email, new_email=body.new_email, name=body.name)
    return context.make(name, change)


@router.post("/{name}/users/remove")
def remove_user(name: str, body: FormerUser, context: Context) -> TenantView:
    return context.make(name, tenants.remove_user(name, body.email))


@router.put("/{name}/plan")
def subscribe(name: str, body: Agreement, context: Context) -> TenantView:
    agreed = context.agreed(body, context.store.tenant(name).subscription)
    payments.subscribe(name, agreed, context.store, context.config, now=context.now)
    return context.changed(name)


@router.put("/{name}/billing")
def bill(name: str, body: Billing, context: Context) -> TenantView:
    before = context.store.tenant(name).billing
    address = tenants.billing_address(before, body.model_dump(), now=context.now, by=context.admin)
    payments.bill(name, address, context.store, context.config)
    return context.changed(name)
