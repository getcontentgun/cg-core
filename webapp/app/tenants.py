"""What can be done with a tenant. The console and the API of the webapp call the same functions:
each checks what it is given and returns the change. preview() shows what a change does, make()
carries it out.

What the other services have no use for, the plan, the company and the billing address, needs no
make(): it goes straight into the store."""

import hashlib
import secrets
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.config import Settings
from app.countries import COUNTRIES, GERMANY
from app.errors import Refusal
from app.rules import DOMAIN, NAME, NAME_RULE, is_address, normalize
from app.store import (
    API,
    MODULES,
    MONTH,
    OWNER,
    PERIODS,
    PUBLISH,
    TRANSCRIBE,
    BillingAddress,
    Change,
    Plan,
    Store,
    Subscription,
    Tenant,
    User,
)
from app.tenants_file import Preview, TenantsFile

LOCAL_ZONE = ZoneInfo("Europe/Berlin")
ACTIVE = "active"
LOCKED = "locked"
NO_BUNDLE = "no bundle"
BILLING_FIELDS = ("company", "addition", "street", "zip", "city", "country", "vat_id", "email")


def preview(change: Change, store: Store, config: Settings) -> Preview:
    return TenantsFile(store, config).preview(change)


def make(change: Change, store: Store, config: Settings) -> None:
    """Carries out a change that the other services have to learn about, or changes nothing. Whoever
    may not sign in after it is signed out."""

    def with_the_sessions(store: Store) -> None:
        change(store)
        store.end_sessions_of_strangers(config.admins)

    TenantsFile(store, config).make(with_the_sessions)


def status_of(tenant: Tenant) -> str:
    """Whether a tenant can work: one without a bundle of its own sees the built-in demo."""
    if tenant.locked_at is not None:
        return LOCKED
    return ACTIVE if tenant.brands else NO_BUNDLE


def new_key() -> tuple[str, str]:
    """An API key and its hash. Only the hash is ever stored."""
    key = secrets.token_hex(32)
    return key, f"sha256:{hashlib.sha256(key.encode('utf-8')).hexdigest()}"


def local_day(seconds: float) -> str:
    """The day of a time where ContentGun's customers are, as YYYY-MM-DD."""
    return str(datetime.fromtimestamp(seconds, UTC).astimezone(LOCAL_ZONE).date())


def checked_name(name: str) -> str:
    if not NAME.fullmatch(name):
        raise Refusal("invalid_name", f"{name!r} is no valid name: it must use {NAME_RULE}.")
    return name


def checked_address(address: str) -> str:
    address = normalize(address)
    if not is_address(address):
        raise Refusal("invalid_email", f"{address!r} is no mail address such as team@acme.example.")
    return address


def checked_domain(domain: str) -> str:
    domain = normalize(domain)
    if not DOMAIN.fullmatch(domain):
        raise Refusal(
            "invalid_domain",
            f"{domain!r} is no domain name such as acme.example. Give the name alone, without @, "
            "and a name with non-ASCII letters in its xn-- form.",
        )
    return domain


def checked_country(country: str) -> str:
    if country.upper() not in COUNTRIES:
        raise Refusal(
            "invalid_country", f"{country!r} is no country: write it with two letters, such as DE."
        )
    return country.upper()


def checked_day(day: str) -> str:
    try:
        return str(date.fromisoformat(day.strip()))
    except ValueError:
        raise Refusal("invalid_day", f"{day!r} is no day such as 2027-01-31.") from None


def agreed(
    plan: Plan,
    before: Subscription | None = None,
    *,
    today: str,
    period: str | None = None,
    price_cents: int | None = None,
    starts_on: str | None = None,
    free_months: int | None = None,
    ends_on: str | None = None,
) -> Subscription:
    """The plan of a tenant with what was agreed. What is not given stays as it was, as long as the
    tenant keeps the plan. A new plan starts today, is paid by the month, and has the price that the
    catalog has now. An empty ends_on takes the end away."""
    if before is None or before.plan != plan.name:
        before = Subscription(plan.name, MONTH, plan.price_month_cents, today, 0, None)
    period = period or before.period
    if period not in PERIODS:
        raise Refusal(
            "invalid_period", f"A plan is paid by {' or '.join(PERIODS)}, not by {period!r}."
        )
    if price_cents is None:
        kept = period == before.period
        price_cents = before.price_cents if kept else plan.price_cents(period)
    if free_months is None:
        free_months = before.free_months
    if price_cents < 0 or free_months < 0:
        raise Refusal("invalid_price", "Neither the price nor the free months can be less than 0.")
    starts_on = checked_day(starts_on) if starts_on else before.starts_on
    if ends_on is None:
        ends_on = before.ends_on
    ends_on = checked_day(ends_on) if ends_on else None
    if ends_on is not None and ends_on < starts_on:
        raise Refusal("invalid_end", f"The plan cannot end on {ends_on}: it starts on {starts_on}.")
    return Subscription(plan.name, period, price_cents, starts_on, free_months, ends_on)


def add(
    name: str,
    *,
    now: int,
    company: str = "",
    emails: Sequence[str] = (),
    owner_name: str = "",
    modules: Collection[str] = (),
    key_hash: str | None = None,
    subscription: Subscription | None = None,
) -> Change:
    """A new tenant. It sees every bundle until it is restricted to its own. owner_name is the name
    of the first address."""
    addresses = dict.fromkeys(checked_address(email) for email in emails)
    tenant = Tenant(
        name=checked_name(name),
        company=company.strip(),
        transcribe=TRANSCRIBE in modules,
        publish=PUBLISH in modules,
        api=API in modules,
        default_template=None,
        locked_at=None,
        created_at=now,
        users=tuple(
            User(address, "" if position else owner_name.strip(), OWNER, now)
            for position, address in enumerate(addresses)
        ),
        api_keys=() if key_hash is None else (key_hash,),
        subscription=subscription,
    )
    return lambda store: store.add_tenant(tenant)


def restrict(tenant: str, bundles: Sequence[str], default_template: str | None = None) -> Change:
    """The bundles a tenant sees, every one of them, and its default template, by default the card
    of the first bundle."""
    if not bundles:
        raise Refusal("invalid_bundles", "Name at least one bundle.")
    bundles = tuple(dict.fromkeys(checked_name(bundle) for bundle in bundles))
    default_template = default_template or f"{bundles[0]}/card"
    bundle, _, template = default_template.partition("/")
    if not (NAME.fullmatch(bundle) and NAME.fullmatch(template)):
        raise Refusal(
            "invalid_template",
            f"{default_template!r} is no template id such as {bundles[0]}/card.",
        )
    if bundle not in bundles:
        raise Refusal(
            "invalid_template",
            f"The default template {default_template} is in none of the bundles "
            f"{', '.join(bundles)}.",
        )
    return lambda store: store.restrict(tenant, bundles, default_template)


def user_limit(tenant: Tenant, store: Store) -> int | None:
    """How many users the plan of a tenant has room for. None is no limit."""
    return None if tenant.subscription is None else store.plan(tenant.subscription.plan).users


def add_user(
    tenant: str, email: str, *, now: int, name: str = "", within_plan: bool = False
) -> Change:
    """A user who may sign in. One that the tenant has already only gets the name. within_plan
    refuses one more than the plan has room for."""
    user = User(checked_address(email), name.strip(), OWNER, now)

    def change(store: Store) -> None:
        if within_plan:
            _check_room(store.tenant(tenant), user, store)
        store.add_user(tenant, user)

    return change


def _check_room(tenant: Tenant, user: User, store: Store) -> None:
    limit = user_limit(tenant, store)
    if limit is None or user.email in {known.email for known in tenant.users}:
        return
    if len(tenant.users) >= limit:
        raise Refusal(
            "user_limit",
            f"The plan {tenant.subscription.plan} has no room for one more: {tenant.name} has "
            f"{len(tenant.users)} of {limit} users.",
            limit=limit,
        )


def change_user(tenant: str, email: str, *, new_email: str, name: str | None = None) -> Change:
    """Another address or another name for a user. With a new address they sign in anew, and the old
    one opens nothing any more."""
    before, after = normalize(email), checked_address(new_email)
    name = None if name is None else name.strip()
    return lambda store: store.change_user(tenant, before, after, name)


def remove_user(tenant: str, email: str) -> Change:
    address = normalize(email)
    return lambda store: store.remove_user(tenant, address)


def add_domain(tenant: str, domain: str) -> Change:
    """A domain whose every address may sign in through claude.ai, except those of other tenants."""
    domain = checked_domain(domain)
    return lambda store: store.add_domain(tenant, domain)


def remove_domain(tenant: str, domain: str) -> Change:
    domain = normalize(domain)
    return lambda store: store.remove_domain(tenant, domain)


def switch(tenant: str, module: str, on: bool) -> Change:
    if module not in MODULES:
        raise Refusal(
            "invalid_module", f"There is no module {module!r}, only {', '.join(MODULES)}."
        )
    return lambda store: store.switch(tenant, module, on)


def replace_keys(tenant: str, key_hash: str, *, now: int) -> Change:
    return lambda store: store.replace_keys(tenant, key_hash, now)


def lock(tenant: str, *, now: int) -> Change:
    """Keeps everybody of a tenant out. All that is stored about it stays."""
    return lambda store: store.lock(tenant, now)


def unlock(tenant: str) -> Change:
    return lambda store: store.unlock(tenant)


def remove(tenant: str) -> Change:
    """Deletes a tenant from the database and the file. contentgun-assets refuses that as long as
    the bucket holds a bundle of it."""
    return lambda store: store.remove_tenant(tenant)


def billing_address(
    before: BillingAddress | None, changes: Mapping[str, str], *, now: int, by: str
) -> BillingAddress:
    """The billing address of a tenant after a change of some of its fields. Without a country it is
    in Germany."""
    values = {
        field: changes.get(field, "" if before is None else getattr(before, field)).strip()
        for field in BILLING_FIELDS
    }
    if values["email"]:
        values["email"] = checked_address(values["email"])
    values["country"] = checked_country(values["country"] or GERMANY)
    return BillingAddress(**values, changed_at=now, changed_by=by)
