import fcntl
import logging
from dataclasses import replace
from threading import Thread

import httpx
import pytest

from app import payments
from app.errors import Refusal
from app.mailer import Mailer
from app.payments import LOCK_FILE, NO_TAX, Link, Payment
from app.store import MONTH, YEAR, Store, StripeCustomer
from app.tenants import local_day
from tests.conftest import ACME, NOW, STUDIO, USER, Clock, running, signed_in
from tests.fake_stripe import LIVE_KEY, after, message, signed, utc

DAY = 24 * 3600
TODAY = "2026-12-24"
LATER = ACME.subscription
AT_ONCE = replace(LATER, starts_on="2026-12-01", free_months=0)
OUT = httpx.ConnectError("refused")
NO = (400, {"message": "No."})
GONE = (404, {"code": "resource_missing", "message": "No."})


class Acme:
    """The tenant acme, and what is done with it at the time that Stripe has."""

    def __init__(self, store, config, stripe):
        self.store, self.config, self.stripe = store, config, stripe
        store.add_tenant(ACME)

    @property
    def tenant(self):
        return self.store.tenant("acme")

    @property
    def payment(self):
        return payments.payment_of(self.tenant, self.config, local_day(self.stripe.now))

    @property
    def subscription(self):
        """The newest one at Stripe."""
        return list(self.stripe.subscriptions.values())[-1]

    @property
    def vat_ids(self):
        (listed,) = self.stripe.tax_ids.values()
        return list(listed.values())

    def checkout(self):
        return payments.checkout("acme", self.store, self.config, now=self.stripe.now)

    def read(self):
        return payments.read("acme", self.store, self.config, now=self.stripe.now)[1]

    def agree(self, **changes):
        agreed = replace(self.tenant.subscription, **changes)
        payments.subscribe("acme", agreed, self.store, self.config, now=self.stripe.now)

    def bill(self, **changes):
        payments.bill("acme", replace(self.tenant.billing, **changes), self.store, self.config)

    def end(self):
        return payments.end("acme", self.store, self.config)

    def pay(self, subscription=AT_ONCE, by="card"):
        """acme opens its link and enters how it pays."""
        self.store.subscribe("acme", subscription)
        self.checkout()
        self.stripe.pay(by)
        self.stripe.asked.clear()
        return self.read()


@pytest.fixture
def acme(store, config, stripe):
    return Acme(store, config, stripe)


def refused(act, *arguments, **changes):
    with pytest.raises(Refusal) as caught:
        act(*arguments, **changes)
    return caught.value.code


def row(**changes):
    values = dict.fromkeys(("subscription", "paid_until", "trial_ends_on", "invoice_error"))
    return StripeCustomer(
        **({"customer": "cus_1", "live": False, "status": "active", "asked_at": NOW} | values)
        | changes
    )


@pytest.mark.parametrize(
    ("known", "payment", "sentence"),
    [
        (None, Payment("none", None, None), "no payment method yet"),
        (row(status=None), Payment("none", None, None), "no payment method yet"),
        (
            row(status="trialing", trial_ends_on="2027-03-01", paid_until="2027-02-28"),
            Payment("trial", "2027-03-01", None),
            "first charge on 2027-03-01",
        ),
        (row(), Payment("charging", None, None), "being charged"),
        (row(paid_until="2026-12-23"), Payment("charging", None, None), "being charged"),
        (row(paid_until=TODAY), Payment("paid", TODAY, None), "paid until 2026-12-24"),
        (
            row(status="past_due", paid_until="2027-01-01"),
            Payment("failed", None, None),
            "payment failed",
        ),
        (row(status="unpaid"), Payment("failed", None, None), "payment failed"),
        (
            row(paid_until="2027-01-01", invoice_error="No such place."),
            Payment("invoice_problem", None, "No such place."),
            "problem with the invoice: No such place",
        ),
        (
            row(status="canceled", paid_until="2027-01-01", invoice_error="No such place."),
            Payment("ended", None, None),
            "subscription ended",
        ),
        (row(live=True), Payment("none", None, None), "no payment method yet"),
    ],
)
def test_what_stripe_has_said_is_one_of_a_few_states(config, stripe, known, payment, sentence):
    found = payments.payment_of(replace(ACME, stripe=known), config, TODAY)
    assert (found, payments.sentence_of(found)) == (payment, sentence)


def test_without_stripe_there_is_nothing_to_say(config, store):
    store.add_tenant(replace(ACME, stripe=row()))
    assert payments.payment_of(store.tenant("acme"), config, TODAY) is None
    for act in (payments.checkout, payments.read):
        assert refused(act, "acme", store, config, now=NOW) == "stripe_off"
    payments.subscribe("acme", AT_ONCE, store, config, now=NOW)
    payments.bill("acme", replace(ACME.billing, zip=""), store, config)
    assert store.tenant("acme").subscription == AT_ONCE
    assert store.tenant("acme").billing.zip == ""
    assert not payments.end("acme", store, config)


@pytest.mark.parametrize(
    ("starts_on", "free_months", "day"),
    [
        ("2027-01-01", 0, "2027-01-01"),
        ("2027-01-01", 2, "2027-03-01"),
        ("2027-01-31", 1, "2027-02-28"),
        ("2027-12-31", 2, "2028-02-29"),
        ("2027-06-15", 12, "2028-06-15"),
    ],
)
def test_the_free_months_come_before_the_first_charge(starts_on, free_months, day):
    subscription = replace(LATER, starts_on=starts_on, free_months=free_months)
    assert payments.first_charge(subscription) == day


def test_a_link_asks_for_what_was_agreed(acme, stripe):
    link = acme.checkout()
    (session,) = stripe.links.values()
    assert link == Link(session["url"], NOW + DAY)
    assert session["mode"] == "subscription"
    assert session["line_items"] == {
        "0": {
            "quantity": "1",
            "price_data": {
                "currency": "eur",
                "product": "contentgun_corporate",
                "unit_amount": "9900",
                "recurring": {"interval": "month"},
                "tax_behavior": "exclusive",
            },
        }
    }
    assert session["automatic_tax"] == {"enabled": "true"}
    assert session["subscription_data"] == {"trial_end": str(utc("2027-03-01 12:00"))}
    assert (session["locale"], session["success_url"]) == (
        "de",
        "https://app.contentgun.example/danke",
    )
    (customer,) = stripe.customers.values()
    assert customer == {
        "id": session["customer"],
        "name": "Acme GmbH",
        "email": "ap@acme.example",
        "address": {
            "line1": "Main Street 1",
            "line2": "",
            "postal_code": "12345",
            "city": "Town",
            "country": "DE",
        },
        "preferred_locales": {"0": "de"},
        "metadata": {"tenant": "acme"},
        "tax": {"validate_location": "immediately"},
    }
    assert stripe.products["contentgun_corporate"] == {
        "id": "contentgun_corporate",
        "name": "ContentGun Corporate",
        "tax_code": "txcd_10103001",
    }
    assert acme.payment == Payment("none", None, None)


@pytest.mark.parametrize(
    ("starts_on", "free_months", "trial_end"),
    [
        ("2026-12-01", 0, None),
        (TODAY, 0, None),
        ("2026-12-25", 0, NOW + 2 * DAY + 600),
        ("2026-12-26", 0, utc("2026-12-26 12:00")),
        ("2026-12-01", 1, utc("2027-01-01 12:00")),
    ],
)
def test_a_link_charges_at_once_or_from_the_first_day_that_costs(
    acme, stripe, starts_on, free_months, trial_end
):
    acme.agree(starts_on=starts_on, free_months=free_months)
    acme.checkout()
    (session,) = stripe.links.values()
    found = session.get("subscription_data", {}).get("trial_end")
    assert found == (trial_end and str(trial_end))


@pytest.mark.parametrize(
    ("agreed", "billing", "code", "missing"),
    [
        ({"price_cents": 0}, {}, "no_price", None),
        ({"ends_on": "2027-02-28"}, {}, "ends_before", None),
        ({"starts_on": "2026-01-01", "ends_on": "2026-12-23"}, {}, "ends_before", None),
        ({}, {"street": "", "email": ""}, "billing_incomplete", ["street", "email"]),
        ({}, {"country": "Germany"}, "billing_incomplete", ["country"]),
        ({}, {"country": "AT"}, "vat_id_missing", None),
    ],
)
def test_there_is_no_link_without_all_that_an_invoice_needs(
    acme, stripe, agreed, billing, code, missing
):
    acme.agree(**agreed)
    acme.bill(**billing)
    with pytest.raises(Refusal) as caught:
        acme.checkout()
    assert (caught.value.code, caught.value.details.get("missing")) == (code, missing)
    assert stripe.asked == []


def test_there_is_no_link_without_a_plan_or_an_address(store, config, stripe):
    store.add_tenant(STUDIO)
    assert refused(payments.checkout, "studio", store, config, now=NOW) == "no_plan"
    store.subscribe("studio", LATER)
    with pytest.raises(Refusal) as caught:
        payments.checkout("studio", store, config, now=NOW)
    assert caught.value.details == {"missing": list(payments.ON_AN_INVOICE)}


@pytest.mark.parametrize(
    ("country", "given", "expected"),
    [("AT", "atu 123.456-78", ["ATU12345678"]), ("DE", "", []), ("CH", "CHE-123.456.789", [])],
)
def test_stripe_gets_the_vat_id_of_a_company_in_the_eu(acme, country, given, expected):
    acme.bill(country=country, vat_id=given)
    acme.checkout()
    assert acme.vat_ids == expected


def test_a_new_link_ends_the_one_before_and_is_for_the_same_customer(acme, stripe):
    first = acme.checkout()
    acme.bill(street="Main Street 2")
    second = acme.checkout()
    assert first != second
    assert [link["status"] for link in stripe.links.values()] == ["expired", "open"]
    (customer,) = stripe.customers.values()
    assert customer["address"]["line1"] == "Main Street 2"
    assert len(stripe.products) == 1


def test_a_link_that_cannot_be_closed_keeps_the_plan_it_is_for(acme, stripe):
    acme.checkout()
    stripe.instead["POST checkout/sessions"] = NO
    assert refused(acme.agree, price_cents=12900) == "stripe_refused"
    assert acme.tenant.subscription == LATER


def test_a_link_that_is_used_at_this_very_moment_needs_no_closing(acme, stripe):
    acme.checkout()
    (link,) = stripe.links.values()
    page = stripe._page

    def use_it_meanwhile(found):
        listed = page([dict(one) for one in found])
        link["status"] = "complete"
        return listed

    stripe._page = use_it_meanwhile
    acme.agree(price_cents=12900)
    assert stripe.changes()[-1] == f"POST checkout/sessions/{link['id']}/expire"
    assert acme.tenant.subscription.price_cents == 12900


def test_whoever_pays_gets_no_second_link(acme, stripe):
    acme.pay()
    assert refused(acme.checkout) == "pays_already"
    acme.subscription["status"] = "past_due"
    assert refused(acme.checkout) == "pays_already"
    acme.subscription["status"] = "canceled"
    acme.checkout()
    assert len(stripe.customers) == 1


def test_nobody_pays_twice_after_a_restore(acme, store, stripe):
    acme.pay()
    store.remove_tenant("acme")
    store.add_tenant(replace(ACME, subscription=AT_ONCE))
    assert acme.payment.state == "none"
    assert refused(acme.checkout) == "pays_already"
    assert acme.payment.state == "paid"
    assert stripe.changes() == []


def test_a_customer_that_stripe_does_not_know_any_more_is_made_anew(acme, stripe):
    acme.pay()
    stripe.customers.clear()
    assert acme.read() == Payment("none", None, None)
    acme.checkout()
    (customer,) = stripe.customers
    assert acme.tenant.stripe.customer == customer


def test_the_live_mode_knows_nothing_of_the_sandbox(acme, config, stripe):
    acme.pay()
    sandbox = acme.tenant.stripe
    stripe.customers.clear()
    stripe.key = config.stripe_secret_key = LIVE_KEY
    assert acme.payment == Payment("none", None, None)
    acme.bill(zip="54321")
    acme.agree(price_cents=12900)
    assert stripe.changes() == []
    acme.checkout()
    assert acme.tenant.stripe.live
    assert acme.tenant.stripe.customer != sandbox.customer


@pytest.mark.parametrize(
    ("billing", "code"),
    [({"zip": "00000"}, "invalid_address"), ({"vat_id": "DE1"}, "invalid_vat_id")],
)
def test_an_address_without_a_tax_is_refused_by_its_field(acme, stripe, billing, code):
    acme.bill(**billing)
    assert refused(acme.checkout) == code
    assert (stripe.customers, acme.tenant.stripe) == ({}, None)


def test_a_mail_address_that_stripe_does_not_take_is_named(acme, stripe):
    stripe.instead["POST customers"] = (400, {"code": "email_invalid", "message": "Invalid email"})
    assert refused(acme.checkout) == "invalid_email"


def test_a_card_is_paid_at_once_and_a_direct_debit_takes_days(acme, stripe):
    assert acme.pay() == Payment("paid", "2027-01-23", None)
    acme.end()
    assert acme.pay(by="debit") == Payment("charging", None, None)
    stripe.invoices[0]["status"] = "paid"
    assert acme.read() == Payment("paid", "2027-01-23", None)


def test_what_was_paid_before_counts_until_it_is_used_up(acme, stripe):
    acme.pay()
    stripe.now = after(NOW, MONTH) - DAY
    stripe._charge(acme.subscription, paid=False)
    assert acme.read() == Payment("paid", "2027-01-23", None)
    stripe.now += DAY
    assert acme.read() == Payment("charging", None, None)


def test_the_free_months_are_a_trial(acme):
    assert acme.pay(LATER) == Payment("trial", "2027-03-01", None)


def test_an_invoice_that_stripe_cannot_finish_is_a_problem(acme, stripe):
    acme.pay()
    stripe.invoices[0]["last_finalization_error"] = {"code": "x", "message": "No such place."}
    assert acme.read() == Payment("invoice_problem", None, "No such place.")


def test_a_tax_that_stripe_has_switched_off_comes_back_with_the_address(acme):
    acme.pay()
    acme.subscription["automatic_tax"] = {"enabled": False}
    assert acme.read() == Payment("invoice_problem", None, NO_TAX)
    acme.bill(zip="54321")
    assert acme.subscription["automatic_tax"] == {"enabled": True}
    assert acme.payment == Payment("paid", "2027-01-23", None)


def test_the_end_of_a_plan_gets_to_stripe_once_somebody_pays(acme, stripe):
    acme.pay(replace(AT_ONCE, ends_on="2027-06-30"))
    assert acme.subscription["cancel_at"] == utc("2027-06-30 22:00")
    stripe.asked.clear()
    acme.read()
    assert stripe.changes() == []


def test_a_plan_of_somebody_who_does_not_pay_is_none_of_stripes_business(acme, stripe):
    acme.agree(price_cents=12900)
    assert (acme.tenant.subscription.price_cents, stripe.asked) == (12900, [])


def test_a_new_plan_ends_the_link_to_the_old_price(acme, stripe):
    acme.checkout()
    acme.agree(price_cents=12900)
    assert [link["status"] for link in stripe.links.values()] == ["expired"]
    assert acme.tenant.subscription.price_cents == 12900


def test_another_price_counts_from_the_next_invoice(acme, stripe):
    acme.pay()
    acme.agree(plan="agency", price_cents=29900)
    (item,) = acme.subscription["items"]["data"]
    assert (item["price"]["product"], item["price"]["unit_amount"]) == ("contentgun_agency", 29900)
    assert stripe.products["contentgun_agency"]["name"] == "ContentGun Agency"
    assert len(stripe.invoices) == 1
    assert acme.payment == Payment("paid", "2027-01-23", None)


def test_a_year_in_place_of_a_month_is_charged_at_once(acme, stripe):
    acme.pay()
    acme.agree(period=YEAR, price_cents=99000)
    assert len(stripe.invoices) == 2
    assert acme.payment == Payment("paid", "2027-12-23", None)


def test_what_is_given_back_for_a_year_is_not_what_is_paid(acme):
    acme.pay(replace(AT_ONCE, period=YEAR, price_cents=99000))
    acme.agree(period=MONTH, price_cents=9900)
    assert acme.payment == Payment("paid", "2027-01-23", None)


def test_during_the_free_months_a_change_costs_nothing(acme, stripe):
    acme.pay(LATER)
    acme.agree(period=YEAR, price_cents=99000)
    assert (acme.subscription["status"], len(stripe.invoices)) == ("trialing", 1)
    assert acme.payment == Payment("trial", "2027-03-01", None)


def test_the_first_charge_moves_with_the_free_months(acme):
    acme.pay(LATER)
    acme.agree(free_months=3)
    assert acme.subscription["trial_end"] == utc("2027-04-01 12:00")
    assert acme.payment == Payment("trial", "2027-04-01", None)
    acme.agree(starts_on="2026-12-01", free_months=0)
    assert acme.payment == Payment("paid", "2027-01-23", None)


def test_another_price_leaves_the_day_of_the_first_charge(acme, stripe):
    acme.pay(replace(LATER, starts_on="2026-12-25", free_months=0))
    stripe.now += DAY
    acme.agree(price_cents=12900)
    assert acme.subscription["trial_end"] == NOW + 2 * DAY + 600


def test_another_price_leaves_an_end_that_somebody_has_set_at_stripe(acme):
    acme.pay()
    acme.subscription["cancel_at"] = utc("2027-01-31 23:00")
    acme.agree(price_cents=12900)
    assert acme.subscription["cancel_at"] == utc("2027-01-31 23:00")


def test_what_changes_nothing_for_stripe_is_not_sent(acme, stripe):
    acme.pay()
    acme.agree()
    acme.agree(starts_on="2027-02-01", free_months=3)
    assert stripe.changes() == []


def test_an_end_comes_moves_and_goes(acme, stripe):
    acme.pay()
    acme.agree(ends_on="2027-01-31")
    assert acme.subscription["cancel_at"] == utc("2027-01-31 23:00")
    acme.agree(ends_on="2027-03-28")
    assert acme.subscription["cancel_at"] == utc("2027-03-28 22:00")
    acme.agree(ends_on=None)
    assert acme.subscription["cancel_at"] is None
    acme.agree(ends_on="2026-12-23")
    assert acme.payment == Payment("ended", None, None)


@pytest.mark.parametrize("answer", [OUT, NO, GONE])
def test_a_plan_that_stripe_refuses_is_not_stored(acme, stripe, answer):
    acme.pay()
    stripe.instead["POST subscriptions"] = answer
    assert refused(acme.agree, price_cents=12900) in ("no_stripe", "stripe_refused")
    assert acme.tenant.subscription == AT_ONCE


def test_a_plan_is_stored_even_if_stripe_does_not_answer_afterwards(acme, stripe):
    acme.pay()
    answers = [stripe._listed_subscriptions]

    def answer_once(request):
        if not answers:
            raise OUT
        return answers.pop()(request)

    stripe._listed_subscriptions = answer_once
    acme.agree(price_cents=12900)
    assert acme.tenant.subscription.price_cents == 12900
    assert refused(acme.read) == "no_stripe"


def test_the_address_of_somebody_who_pays_goes_to_stripe(acme, stripe):
    acme.pay()
    acme.bill(company="Acme AG", vat_id="DE 123 456 789")
    (customer,) = stripe.customers.values()
    assert (customer["name"], acme.vat_ids) == ("Acme AG", ["DE123456789"])
    acme.bill(vat_id="DE987654321")
    assert acme.vat_ids == ["DE987654321"]
    acme.bill(vat_id="")
    assert acme.vat_ids == []


def test_an_address_that_stripe_refuses_changes_nothing(acme, stripe):
    acme.pay()
    acme.bill(vat_id="DE123456789")
    before, (customer,) = acme.tenant, [dict(one) for one in stripe.customers.values()]
    for changes, code in (
        ({"zip": "00000", "vat_id": "DE987654321"}, "invalid_address"),
        ({"vat_id": "DE1", "company": "Acme AG"}, "invalid_vat_id"),
        ({"street": ""}, "billing_incomplete"),
        ({"country": "FR", "vat_id": ""}, "vat_id_missing"),
    ):
        assert refused(acme.bill, **changes) == code
    assert acme.tenant == before
    assert (list(stripe.customers.values()), acme.vat_ids) == ([customer], ["DE123456789"])


def test_an_address_may_have_gaps_while_nobody_is_charged(acme, stripe):
    acme.bill(street="")
    assert (acme.tenant.billing.street, stripe.asked) == ("", [])
    acme.bill(street="Main Street 1")
    acme.pay()
    acme.end()
    acme.read()
    acme.bill(street="")
    assert acme.tenant.billing.street == ""


def test_the_end_of_a_tenant_is_the_end_of_its_subscription(acme, stripe):
    assert not acme.end()
    acme.checkout()
    assert not acme.end()
    assert [link["status"] for link in stripe.links.values()] == ["expired"]
    acme.pay()
    assert acme.end()
    assert acme.subscription["status"] == "canceled"
    assert not acme.end()


def test_one_answer_of_stripe_is_stored_at_a_time(acme, config, stripe):
    """The older of two could be stored last otherwise."""
    acme.pay()
    stripe.asked.clear()

    def read():
        store = Store(acme.store.path)
        payments.read("acme", store, config, now=NOW)
        store.close()

    with (config.data_dir / LOCK_FILE).open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        reading = Thread(target=read)
        reading.start()
        reading.join(0.1)
        assert reading.is_alive() and stripe.asked == []
    reading.join(5)
    assert len(stripe.asked) == 1


@pytest.fixture
def mails(monkeypatch):
    """The states that the admins got a mail about."""
    sent = []
    monkeypatch.setattr(
        Mailer,
        "send_payment",
        lambda self, tenant, payment: sent.append((tenant.name, payment.state)),
    )
    return sent


async def tell(client, acme, kind="invoice.paid", **changes):
    """Stripe sends a message about acme."""
    body = message(kind, acme.tenant.stripe.customer, **changes)
    return await client.post("/webhooks/stripe", **signed(body, NOW))


async def test_a_message_has_the_webapp_ask_what_has_happened(acme, config, stripe, mails, caplog):
    caplog.set_level(logging.INFO)
    acme.checkout()
    acme.stripe.pay()
    async with running(config, clock=Clock()) as client:
        response = await tell(client, acme, "checkout.session.completed")
    assert (response.status_code, response.json()) == (200, {"ok": True})
    assert acme.payment == Payment("trial", "2027-03-01", None)
    assert "stripe tenant=acme payment=trial" in caplog.text
    assert "@acme.example" not in caplog.text and "cus_" not in caplog.text
    assert mails == []


async def test_the_admins_hear_once_of_what_nobody_else_sees(acme, config, mails):
    acme.pay()
    async with running(config, clock=Clock()) as client:
        for status in ("past_due", "past_due", "active", "past_due", "canceled", "canceled"):
            acme.subscription["status"] = status
            assert (await tell(client, acme)).status_code == 200
    assert mails == [("acme", "failed"), ("acme", "failed"), ("acme", "ended")]


async def test_a_message_that_is_not_from_stripe_is_refused(acme, config, stripe):
    acme.pay()
    acme.subscription["status"] = "canceled"
    stripe.asked.clear()
    body = message("customer.subscription.deleted", acme.tenant.stripe.customer)
    async with running(config, clock=Clock()) as client:
        answers = [
            await client.post("/webhooks/stripe", json=body),
            await client.post("/webhooks/stripe", **signed(body, NOW, "whsec_other")),
            await client.post("/webhooks/stripe", **signed(body, NOW - 301)),
        ]
    assert {(answer.status_code, answer.json()["code"]) for answer in answers} == {
        (400, "invalid_signature")
    }
    assert (stripe.asked, acme.payment.state) == ([], "paid")


async def test_a_message_in_the_format_that_stripe_recommends_says_what_to_set(config, stripe):
    thin = {
        "object": "v2.core.event",
        "type": "v1.invoice.paid",
        "livemode": False,
        "related_object": {"id": "in_1", "type": "invoice", "url": "/v1/invoices/in_1"},
    }
    async with running(config, clock=Clock()) as client:
        response = await client.post("/webhooks/stripe", **signed(thin, NOW))
    assert (response.status_code, stripe.asked) == (400, [])
    assert "Set the payload format to Snapshot." in response.json()["error"]


async def test_what_is_not_about_a_tenant_is_taken_and_left_alone(acme, config, stripe):
    acme.pay()
    stripe.asked.clear()
    async with running(config, clock=Clock()) as client:
        for body in (
            message("invoice.paid", "cus_somebody"),
            message("invoice.paid", None),
            message("invoice.paid", acme.tenant.stripe.customer, livemode=True),
        ):
            response = await client.post("/webhooks/stripe", **signed(body, NOW))
            assert (response.status_code, response.json()) == (200, {"ok": True})
    assert stripe.asked == []


async def test_a_message_comes_again_if_stripe_has_no_answer(acme, config, stripe, mails, caplog):
    acme.pay()
    acme.subscription["status"] = "past_due"
    stripe.instead["GET"] = OUT
    async with running(config, clock=Clock()) as client:
        response = await tell(client, acme)
        assert (response.status_code, acme.payment.state) == (503, "paid")
        assert "Could not ask Stripe about tenant=acme: Stripe cannot be reached" in caplog.text
        stripe.instead.clear()
        assert (await tell(client, acme)).status_code == 200
    assert mails == [("acme", "failed")]


async def test_without_the_secret_nobody_listens(acme, config):
    config.stripe_webhook_secret = ""
    async with running(config, clock=Clock()) as client:
        response = await client.post("/webhooks/stripe", **signed(message("x", "cus_1"), NOW))
    assert response.status_code == 404


async def test_the_admin_gets_the_link_and_sees_the_state(acme, config, outbox):
    async with signed_in(config, outbox) as client:
        before = (await client.get("/api/tenants/acme")).json()
        made = await client.post("/api/tenants/acme/checkout")
        acme.stripe.pay()
        refusal = await client.post("/api/tenants/acme/checkout")
        listed = (await client.get("/api/tenants")).json()
    assert before["payment"] == {"state": "none", "day": None, "problem": None}
    assert made.json()["url"].startswith("https://checkout.stripe.example/")
    assert made.json()["expires_at"] == NOW + DAY
    assert made.json()["tenant"] == before
    assert (refusal.status_code, refusal.json()["code"]) == (409, "pays_already")
    assert listed[0]["payment"] == {"state": "trial", "day": "2027-03-01", "problem": None}


@pytest.mark.parametrize(
    ("answer", "status_code", "code"),
    [(OUT, 502, "no_stripe"), (NO, 409, "stripe_refused")],
)
async def test_what_goes_wrong_at_stripe_has_a_code(
    acme, config, stripe, outbox, answer, status_code, code
):
    stripe.instead["POST checkout/sessions"] = answer
    async with signed_in(config, outbox) as client:
        response = await client.post("/api/tenants/acme/checkout")
    assert (response.status_code, response.json()["code"]) == (status_code, code)


async def test_the_address_that_an_owner_enters_goes_to_stripe_as_well(
    acme, config, stripe, outbox, caplog
):
    acme.pay()
    fields = ("company", "addition", "street", "zip", "city", "country", "vat_id", "email")
    body = {field: getattr(ACME.billing, field) for field in fields}
    async with signed_in(config, outbox, USER) as client:
        changed = await client.put("/api/account/billing", json=body | {"zip": "54321"})
        refusal = await client.put("/api/account/billing", json=body | {"zip": "00000"})
        stripe.instead["POST"] = (403, {"message": "This key may not do that."})
        secret = await client.put("/api/account/billing", json=body)
    (customer,) = stripe.customers.values()
    assert (secret.status_code, secret.json()["code"]) == (502, "no_stripe")
    assert "key" not in secret.json()["error"]
    assert "tenant=acme: Stripe says: This key may not do that." in caplog.text
    assert changed.status_code == 200 and "payment" not in changed.json()
    assert (refusal.status_code, refusal.json()["code"]) == (400, "invalid_address")
    assert customer["address"]["postal_code"] == acme.tenant.billing.zip == "54321"
