"""How the tenants pay. The webapp knows what was agreed and where the invoices go, and Stripe gets
it from here: it collects the money, writes the invoices and adds the tax. How a tenant pays and
until when it has paid is what Stripe knows, and read() asks for it.

Stripe gets a change first and the database last, so a change that Stripe refuses is none. The
console and the API of the webapp call the same functions."""

import fcntl
import re
from calendar import monthrange
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

from app.config import Settings
from app.countries import COUNTRIES, EU, GERMANY
from app.errors import Refusal
from app.store import BillingAddress, Plan, Store, StripeCustomer, Subscription, Tenant
from app.stripe import Answer, Declined, Stripe, connect
from app.tenants import LOCAL_ZONE, local_day

LOCK_FILE = "payments.lock"
# Software as a service for companies, which is what Stripe Tax goes by.
TAX_CODE = "txcd_10103001"
# Stripe wants the end of a trial to be 48 hours away when a link is made.
SHORTEST_TRIAL_S = 48 * 3600 + 600
ON_AN_INVOICE = ("company", "street", "zip", "city", "country", "email")

NONE = "none"
TRIAL = "trial"
CHARGING = "charging"
PAID = "paid"
FAILED = "failed"
INVOICE_PROBLEM = "invoice_problem"
ENDED = "ended"
State = Literal["none", "trial", "charging", "paid", "failed", "invoice_problem", "ended"]
# What the admins get a mail about, because nobody else does anything about it.
NEEDS_THE_ADMIN = (FAILED, INVOICE_PROBLEM, ENDED)

# The words of Stripe for a subscription that costs nothing any more, and for one that should.
OVER = ("canceled", "incomplete_expired")
UNPAID = ("past_due", "unpaid", "incomplete", "paused")
NO_TAX = "Stripe does not know the billing address and adds no tax any more."


@dataclass(frozen=True)
class Payment:
    """How a tenant pays. day is the one of the first charge, or the last one that is paid for.
    problem is what is wrong with its invoices."""

    state: State
    day: str | None
    problem: str | None


@dataclass(frozen=True)
class Link:
    """A page of Stripe on which a customer enters how it pays, once."""

    url: str
    expires_at: int


def payment_of(tenant: Tenant, config: Settings, today: str) -> Payment | None:
    """How a tenant pays, as far as Stripe has told. None if Stripe is off."""
    if not config.stripe_secret_key:
        return None
    known = _known(tenant, config)
    if known is None or known.status is None:
        return Payment(NONE, None, None)
    if known.status in OVER:
        return Payment(ENDED, None, None)
    if known.invoice_error is not None:
        return Payment(INVOICE_PROBLEM, None, known.invoice_error)
    if known.status in UNPAID:
        return Payment(FAILED, None, None)
    if known.status == "trialing":
        return Payment(TRIAL, known.trial_ends_on, None)
    # A direct debit takes days, and the subscription is active all the while.
    if known.paid_until is None or known.paid_until < today:
        return Payment(CHARGING, None, None)
    return Payment(PAID, known.paid_until, None)


def sentence_of(payment: Payment) -> str:
    """How a tenant pays, in the words of the console."""
    return {
        NONE: "no payment method yet",
        TRIAL: f"first charge on {payment.day}",
        CHARGING: "being charged",
        PAID: f"paid until {payment.day}",
        FAILED: "payment failed",
        INVOICE_PROBLEM: f"problem with the invoice: {(payment.problem or '').rstrip('.')}",
        ENDED: "subscription ended",
    }[payment.state]


def first_charge(subscription: Subscription) -> str:
    """The first day that costs something: the free months come before it."""
    start = date.fromisoformat(subscription.starts_on)
    years, month = divmod(start.month - 1 + subscription.free_months, 12)
    year, month = start.year + years, month + 1
    return str(date(year, month, min(start.day, monthrange(year, month)[1])))


def checkout(name: str, store: Store, config: Settings, *, now: int) -> Link:
    """Makes the link on which a tenant enters how it pays. Stripe then charges what was agreed. The
    links from before stop working."""
    _check_on(config)
    tenant = store.tenant(name)
    subscription = tenant.subscription
    if subscription is None:
        raise Refusal("no_plan", f"{name} has no plan, so there is nothing to pay.")
    if not subscription.price_cents:
        raise Refusal("no_price", f"The plan of {name} costs nothing.")
    first = max(first_charge(subscription), local_day(now))
    if subscription.ends_on is not None and subscription.ends_on < first:
        raise Refusal(
            "ends_before",
            f"The plan of {name} ends on {subscription.ends_on}, before the first charge on "
            f"{first}.",
        )
    billing = _complete(name, tenant.billing)
    _, payment = read(name, store, config, now=now)
    if payment.state not in (NONE, ENDED):
        raise Refusal("pays_already", f"{name} pays through Stripe: {sentence_of(payment)}.")
    with _alone(config), connect(config) as api:
        known = _known(store.tenant(name), config)
        customer = _put_customer(api, known and known.customer, name, billing)
        if known is None or known.customer != customer:
            store.update_stripe(name, _new_customer(customer, config, now))
        _put_product(api, store.plan(subscription.plan))
        _close_links(api, customer)
        answer = api.post(
            "checkout/sessions",
            mode="subscription",
            customer=customer,
            line_items=[{"quantity": 1, "price_data": _price(subscription)}],
            automatic_tax={"enabled": True},
            subscription_data={"trial_end": _trial_end(subscription, now)},
            locale="de",
            success_url=f"{config.public_app_url}/danke",
        )
    return Link(answer["url"], answer["expires_at"])


def read(
    name: str, store: Store, config: Settings, *, now: int
) -> tuple[Payment | None, Payment | None]:
    """Asks Stripe how a tenant pays, and stores the answer. Returns what was known before, and what
    is known now."""
    _check_on(config)
    today = local_day(now)
    with _alone(config), connect(config) as api:
        tenant = store.tenant(name)
        before = payment_of(tenant, config, today)
        known = _known(tenant, config)
        customer = known.customer if known else _find_customer(api, name)
        if customer is None:
            return before, before
        subscriptions = _subscriptions(api, customer)
        running = _running(subscriptions)
        agreed = tenant.subscription
        # A link cannot say when the subscription ends, so it gets to know it here.
        if running and running["cancel_at"] is None and agreed and (agreed.ends_on or "") >= today:
            _put_end(api, running, agreed.ends_on, now)
        newest = running or next(iter(subscriptions), None)
        store.update_stripe(name, _said(api, customer, newest, config, now))
        return before, payment_of(store.tenant(name), config, today)


def subscribe(
    name: str, subscription: Subscription, store: Store, config: Settings, *, now: int
) -> None:
    """Stores the plan of a tenant. Whoever pays through Stripe is charged by it from now on, and
    the difference for the time that is paid already is on the next invoice."""
    before = store.tenant(name)
    known = _known(before, config)
    if known is None:
        store.subscribe(name, subscription)
        return
    with _alone(config), connect(config) as api:
        # Nobody may accept the old price any more.
        _close_links(api, known.customer)
        running = _running(_subscriptions(api, known.customer))
        if running is not None:
            _put_product(api, store.plan(subscription.plan))
            _put_terms(api, running, before.subscription, subscription, now)
        store.subscribe(name, subscription)
    # The change is made. If Stripe has no answer to this any more, its message brings the state.
    with suppress(Refusal):
        read(name, store, config, now=now)


def bill(name: str, billing: BillingAddress, store: Store, config: Settings) -> None:
    """Stores the billing address of a tenant. While Stripe writes invoices to it, it has to be one
    that Stripe can tell the tax from."""
    known = _known(store.tenant(name), config)
    if known is None or known.status in OVER:
        store.bill(name, billing)
        return
    _complete(name, billing)
    with connect(config) as api, _if_there():
        _change_customer(api, known.customer, name, billing)
        if known.subscription is not None and known.invoice_error is not None:
            # Stripe switches the tax off when it does not know an address, and never on again.
            api.post(f"subscriptions/{known.subscription}", automatic_tax={"enabled": True})
    store.bill(name, billing)
    if known.invoice_error is not None:
        with suppress(Refusal):
            read(name, store, config, now=billing.changed_at)


def end(name: str, store: Store, config: Settings) -> bool:
    """Ends at once what a tenant pays. The customer and its invoices stay at Stripe. Returns
    whether there was something to end."""
    if not config.stripe_secret_key:
        return False
    with _alone(config), connect(config) as api:
        known = _known(store.tenant(name), config)
        customer = known.customer if known else _find_customer(api, name)
        if customer is None:
            return False
        _close_links(api, customer)
        running = [one for one in _subscriptions(api, customer) if one["status"] not in OVER]
        for subscription in running:
            _end_now(api, subscription)
    return bool(running)


def _check_on(config: Settings) -> None:
    if not config.stripe_secret_key:
        raise Refusal("stripe_off", "Stripe is off, because STRIPE_SECRET_KEY is not set.")


@contextmanager
def _alone(config: Settings) -> Iterator[None]:
    """One at a time, of the service and of the admin commands. Stripe sends several messages at
    once, and an older answer must not take the place of a newer one."""
    with (config.data_dir / LOCK_FILE).open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _known(tenant: Tenant, config: Settings) -> StripeCustomer | None:
    """The customer of a tenant where the key belongs: the live mode and a sandbox know nothing of
    each other."""
    stripe = tenant.stripe
    if stripe is None or not config.stripe_secret_key or stripe.live != config.stripe_is_live:
        return None
    return stripe


@contextmanager
def _if_there() -> Iterator[None]:
    """Goes on without what Stripe does not know any more: a customer that was deleted there, or one
    of another sandbox."""
    try:
        yield
    except Declined as error:
        if error.reason != "resource_missing":
            raise


def _complete(name: str, billing: BillingAddress | None) -> BillingAddress:
    """A billing address with all that an invoice and its tax need."""
    missing = [field for field in ON_AN_INVOICE if not getattr(billing, field, "")]
    if billing is not None and billing.country not in COUNTRIES and "country" not in missing:
        missing.append("country")
    if missing:
        raise Refusal(
            "billing_incomplete",
            f"The billing address of {name} has no {', '.join(missing)}.",
            missing=missing,
        )
    if billing.country in EU - {GERMANY} and not billing.vat_id:
        raise Refusal(
            "vat_id_missing",
            f"The billing address of {name} has no vat_id, which a company in another country of "
            "the EU needs: without it, the tax of that country would be due.",
        )
    return billing


def _noon(day: str) -> int:
    """A time on a day at which it is that day in UTC as well. Stripe repeats the day of the month
    in UTC, and the midnight that begins March 1 here would be followed by March 29."""
    return int(datetime.combine(date.fromisoformat(day), time(12), UTC).timestamp())


def _midnight_after(day: str) -> int:
    """When a day is over, where ContentGun's customers are."""
    following = date.fromisoformat(day) + timedelta(days=1)
    return int(datetime.combine(following, time(), LOCAL_ZONE).timestamp())


def _day_before(seconds: int) -> str:
    """The last whole day before a time."""
    return str(date.fromisoformat(local_day(seconds)) - timedelta(days=1))


def _trial_end(subscription: Subscription, now: int) -> int | None:
    """When a link charges for the first time. None is at once."""
    first = first_charge(subscription)
    return None if first <= local_day(now) else max(_noon(first), now + SHORTEST_TRIAL_S)


def _product_of(plan: str) -> str:
    return f"contentgun_{plan}"


def _price(subscription: Subscription) -> dict[str, Any]:
    """What was agreed, as a price of Stripe. Stripe has no catalog of prices."""
    return {
        "currency": "eur",
        "product": _product_of(subscription.plan),
        "unit_amount": subscription.price_cents,
        "recurring": {"interval": subscription.period},
        "tax_behavior": "exclusive",
    }


def _put_product(api: Stripe, plan: Plan) -> None:
    """Makes sure that Stripe has the product that the invoices name."""
    product = _product_of(plan.name)
    with _if_there():
        api.get(f"products/{product}")
        return
    api.post("products", id=product, name=f"ContentGun {plan.title}", tax_code=TAX_CODE)


def _list(api: Stripe, path: str, limit: int = 100, **values: Any) -> list[Answer]:
    """What Stripe has of a customer, the newest first."""
    with _if_there():
        return api.get(path, limit=limit, **values)["data"]
    return []


def _find_customer(api: Stripe, name: str) -> str | None:
    """The customer that was made for a tenant. A database that was restored from a backup may not
    have it, and with a second one the tenant would pay twice."""
    found = api.get("customers/search", query=f"metadata['tenant']:'{name}'", limit=1)["data"]
    return found[0]["id"] if found else None


def _new_customer(customer: str, config: Settings, now: int) -> StripeCustomer:
    return StripeCustomer(customer, config.stripe_is_live, None, None, None, None, None, now)


def _subscriptions(api: Stripe, customer: str) -> list[Answer]:
    """All that a customer has ever had."""
    expand = ["data.latest_invoice"]
    return _list(api, "subscriptions", customer=customer, status="all", expand=expand)


def _running(subscriptions: list[Answer]) -> Answer | None:
    return next((one for one in subscriptions if one["status"] not in OVER), None)


def _said(
    api: Stripe, customer: str, subscription: Answer | None, config: Settings, now: int
) -> StripeCustomer:
    """What there is to store about a subscription."""
    if subscription is None:
        return _new_customer(customer, config, now)
    invoice = subscription["latest_invoice"] or {}
    error = (invoice.get("last_finalization_error") or {}).get("message")
    if not subscription["automatic_tax"]["enabled"]:
        error = NO_TAX
    return StripeCustomer(
        customer=customer,
        live=config.stripe_is_live,
        subscription=subscription["id"],
        status=subscription["status"],
        paid_until=_paid_until(api, subscription),
        trial_ends_on=subscription["trial_end"] and local_day(subscription["trial_end"]),
        invoice_error=error,
        asked_at=now,
    )


def _paid_until(api: Stripe, subscription: Answer) -> str | None:
    """The last day that the last paid invoice covers. What a line gives back is for a time that was
    paid before."""
    invoice = subscription["latest_invoice"]
    if invoice is None or invoice["status"] != "paid":
        paid = _list(api, "invoices", 1, subscription=subscription["id"], status="paid")
        invoice = next(iter(paid), None)
    lines = invoice["lines"]["data"] if invoice else []
    ends = [line["period"]["end"] for line in lines if line["amount"] >= 0]
    return _day_before(max(ends)) if ends else None


def _close_links(api: Stripe, customer: str) -> None:
    for link in _list(api, "checkout/sessions", customer=customer, status="open"):
        try:
            api.post(f"checkout/sessions/{link['id']}/expire")
        except Declined:
            # Somebody may have paid on it at this very moment.
            if api.get(f"checkout/sessions/{link['id']}")["status"] == "open":
                raise


def _put_terms(
    api: Stripe, running: Answer, before: Subscription | None, after: Subscription, now: int
) -> None:
    """Has a subscription charge what was agreed now."""
    address, item = f"subscriptions/{running['id']}", running["items"]["data"][0]
    price, wanted, trialing = item["price"], _price(after), running["status"] == "trialing"
    if (price["product"], price["unit_amount"], price["recurring"]["interval"]) != (
        wanted["product"],
        wanted["unit_amount"],
        after.period,
    ):
        # Without the anchor, a year that follows a month would only be charged once it is over.
        restarts = after.period != price["recurring"]["interval"] and not trialing
        api.post(
            address,
            items=[{"id": item["id"], "price_data": wanted}],
            billing_cycle_anchor={"type": "now"} if restarts else None,
            proration_behavior="create_prorations",
        )
    first = first_charge(after)
    if trialing and (before is None or first_charge(before) != first):
        trial_end = _noon(first) if first > local_day(now) else "now"
        api.post(address, trial_end=trial_end, proration_behavior="none")
    if before is None or before.ends_on != after.ends_on:
        _put_end(api, running, after.ends_on, now)


def _put_end(api: Stripe, running: Answer, ends_on: str | None, now: int) -> None:
    """Has a subscription end with a day. Nobody gets money back for a time that is paid."""
    over = None if ends_on is None else _midnight_after(ends_on)
    if over == running["cancel_at"]:
        return
    if over is not None and over <= now:
        _end_now(api, running)
        return
    cancel_at = "" if over is None else over
    api.post(f"subscriptions/{running['id']}", cancel_at=cancel_at, proration_behavior="none")


def _end_now(api: Stripe, running: Answer) -> None:
    with _if_there():
        api.delete(f"subscriptions/{running['id']}")


def _vat_id(billing: BillingAddress) -> str:
    """The VAT ID as Stripe takes it. Stripe Tax asks for none outside of the EU."""
    return re.sub(r"[\s.-]", "", billing.vat_id).upper() if billing.country in EU else ""


def _details(name: str, billing: BillingAddress) -> dict[str, Any]:
    return {
        "name": billing.company,
        "email": billing.email,
        "address": {
            "line1": billing.street,
            "line2": billing.addition,
            "postal_code": billing.zip,
            "city": billing.city,
            "country": billing.country,
        },
        "preferred_locales": ["de"],
        "metadata": {"tenant": name},
        "tax": {"validate_location": "immediately"},
    }


@contextmanager
def _about_the_address() -> Iterator[None]:
    """What Stripe does not take of a billing address, as a refusal that names the field."""
    try:
        yield
    except Declined as error:
        if error.reason == "tax_id_invalid":
            raise Refusal("invalid_vat_id", "This is no VAT ID of a country of the EU.") from None
        if error.reason == "customer_tax_location_invalid":
            raise Refusal(
                "invalid_address", "There is no such place: the zip, the city or the country."
            ) from None
        if error.reason == "email_invalid":
            raise Refusal("invalid_email", "Stripe does not take this mail address.") from None
        raise


def _put_customer(api: Stripe, customer: str | None, name: str, billing: BillingAddress) -> str:
    """The number of the customer with this billing address: the one that Stripe knows already, or a
    new one."""
    if customer is not None:
        with _if_there():
            _change_customer(api, customer, name, billing)
            return customer
    vat_id = _vat_id(billing)
    tax_ids = [{"type": "eu_vat", "value": vat_id}] if vat_id else None
    with _about_the_address():
        return api.post("customers", **_details(name, billing), tax_id_data=tax_ids)["id"]


def _change_customer(api: Stripe, customer: str, name: str, billing: BillingAddress) -> None:
    """Gives a customer another billing address, or leaves it as it was."""
    numbers, vat_id, new = f"customers/{customer}/tax_ids", _vat_id(billing), None
    listed = [one for one in _list(api, numbers) if one["type"] == "eu_vat"]
    with _about_the_address():
        if vat_id and vat_id not in [one["value"] for one in listed]:
            new = api.post(numbers, type="eu_vat", value=vat_id)["id"]
        try:
            api.post(f"customers/{customer}", **_details(name, billing))
        except Refusal:
            if new is not None:
                api.delete(f"{numbers}/{new}")
            raise
    for old in listed:
        if old["value"] != vat_id:
            api.delete(f"{numbers}/{old['id']}")
