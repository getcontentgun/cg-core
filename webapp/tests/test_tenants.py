import hashlib
import re
from dataclasses import replace

import pytest

from app import tenants
from app.config import ROOT_DIR
from app.countries import COUNTRIES, EU, GERMANY
from app.store import API, MONTH, PUBLISH, YEAR, Brand, Plan, Subscription, User
from tests.conftest import ACME, NOW, SOLO, STUDIO, key_hash

CORPORATE = Plan("corporate", "Corporate", 14900, 149000, 3, 5, 2000, True, True, True)
AGREED = Subscription("corporate", MONTH, 9900, "2027-01-01", 2, "2027-12-31")
TODAY = "2027-06-15"


@pytest.mark.parametrize(
    ("attempt", "message"),
    [
        (lambda: tenants.add("Acme", now=NOW), "'Acme' is no valid name"),
        (lambda: tenants.add("acme", now=NOW, emails=["acme"]), "'acme' is no mail address"),
        (lambda: tenants.add_user("acme", "ä@acme.example", now=NOW), "is no mail address"),
        (lambda: tenants.add_user("acme", "a@localhost", now=NOW), "is no mail address"),
        (lambda: tenants.add_domain("acme", "@acme.example"), "is no domain name"),
        (lambda: tenants.add_domain("acme", "müller.example"), "in its xn-- form"),
        (lambda: tenants.restrict("acme", []), "Name at least one bundle"),
        (lambda: tenants.restrict("acme", ["Acme"]), "'Acme' is no valid name"),
        (lambda: tenants.restrict("acme", ["acme"], "demo/card"), "in none of the bundles acme"),
        (lambda: tenants.restrict("acme", ["acme"], "acme/"), "'acme/' is no template id"),
        (lambda: tenants.switch("acme", "locked_at", True), "There is no module 'locked_at'"),
    ],
)
def test_what_does_not_fit_is_refused_before_anything_happens(attempt, message):
    with pytest.raises(RuntimeError, match=re.escape(message)):
        attempt()


def test_a_new_tenant_has_what_was_given(store):
    tenants.add(
        "acme",
        now=NOW,
        company=" Acme GmbH ",
        emails=["Team@Acme.example", "team@acme.example", "max@acme.example"],
        owner_name="Ada Acme",
        modules={PUBLISH, API},
        key_hash=key_hash("one"),
        subscription=AGREED,
    )(store)
    acme = store.tenant("acme")
    assert (acme.company, acme.modules, acme.api_keys) == (
        "Acme GmbH",
        {PUBLISH, API},
        (key_hash("one"),),
    )
    assert acme.users == (
        User("team@acme.example", "Ada Acme", "owner", NOW),
        User("max@acme.example", "", "owner", NOW),
    )
    assert (acme.subscription, acme.brands, acme.default_template) == (AGREED, (), None)


def test_the_default_template_is_the_card_of_the_first_bundle(store):
    store.add_tenant(STUDIO)
    tenants.restrict("studio", ["blue", "red", "blue"])(store)
    assert store.tenant("studio").brands == (Brand("blue"), Brand("red"))
    assert store.tenant("studio").default_template == "blue/card"
    tenants.restrict("studio", ["blue", "red"], "red/quote")(store)
    assert store.tenant("studio").default_template == "red/quote"


def test_addresses_and_domains_are_found_however_they_are_written(store):
    store.add_tenant(ACME)
    tenants.remove_user("acme", " Max@Acme.example")(store)
    tenants.change_user("acme", "TEAM@acme.example ", new_email="Ada@New.example")(store)
    tenants.remove_domain("acme", "ACME.example")(store)
    tenants.add_domain("acme", "New.Acme.example ")(store)
    acme = store.tenant("acme")
    assert [user.email for user in acme.users] == ["ada@new.example"]
    assert acme.domains == ("events.acme.example", "new.acme.example")


def test_a_key_is_new_every_time_and_comes_with_its_hash():
    key, hashed = tenants.new_key()
    assert re.fullmatch(r"[0-9a-f]{64}", key)
    assert hashed == f"sha256:{hashlib.sha256(key.encode()).hexdigest()}"
    assert tenants.new_key()[0] != key


def test_the_status_says_whether_a_tenant_can_work():
    assert [tenants.status_of(tenant) for tenant in (ACME, STUDIO, SOLO)] == [
        "active",
        "no bundle",
        "locked",
    ]


def test_a_day_is_the_one_where_the_customers_are():
    assert tenants.local_day(1_798_761_600 - 3600) == "2027-01-01"
    assert tenants.local_day(1_798_761_600 - 3601) == "2026-12-31"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ({}, Subscription("corporate", MONTH, 14900, TODAY, 0, None)),
        ({"period": YEAR}, Subscription("corporate", YEAR, 149000, TODAY, 0, None)),
        (
            {
                "period": YEAR,
                "price_cents": 0,
                "starts_on": "2027-07-01",
                "free_months": 1,
                "ends_on": "2028-06-30",
            },
            Subscription("corporate", YEAR, 0, "2027-07-01", 1, "2028-06-30"),
        ),
    ],
)
@pytest.mark.parametrize("before", [None, replace(AGREED, plan="creative")])
def test_a_new_plan_takes_what_is_not_given_from_the_catalog(before, given, expected):
    assert tenants.agreed(CORPORATE, before, today=TODAY, **given) == expected


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ({}, AGREED),
        ({"period": MONTH}, AGREED),
        ({"ends_on": "2027-06-30"}, replace(AGREED, ends_on="2027-06-30")),
        ({"ends_on": ""}, replace(AGREED, ends_on=None)),
        ({"free_months": 0}, replace(AGREED, free_months=0)),
        ({"period": YEAR}, replace(AGREED, period=YEAR, price_cents=149000)),
    ],
)
def test_a_plan_that_stays_keeps_what_was_agreed(given, expected):
    assert tenants.agreed(CORPORATE, AGREED, today=TODAY, **given) == expected


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"period": "week"}, "paid by month or year, not by 'week'"),
        ({"price_cents": -1}, "can be less than 0"),
        ({"free_months": -1}, "can be less than 0"),
        ({"starts_on": "31.1.2027"}, "'31.1.2027' is no day such as 2027-01-31"),
        ({"ends_on": "2027-02-30"}, "'2027-02-30' is no day"),
        ({"ends_on": "2026-12-31"}, "cannot end on 2026-12-31: it starts on 2027-01-01"),
    ],
)
def test_an_agreement_that_cannot_be_is_refused(given, message):
    with pytest.raises(RuntimeError, match=re.escape(message)):
        tenants.agreed(CORPORATE, AGREED, today=TODAY, **given)


def test_a_billing_address_keeps_the_fields_that_are_not_given():
    changes = {"street": " Side Street 2 ", "email": "Bills@Acme.example"}
    address = tenants.billing_address(ACME.billing, changes, now=NOW + 1, by="team@acme.example")
    assert address == replace(
        ACME.billing,
        street="Side Street 2",
        email="bills@acme.example",
        changed_at=NOW + 1,
        changed_by="team@acme.example",
    )
    first = tenants.billing_address(None, {"company": "Acme GmbH"}, now=NOW, by="console")
    assert (first.company, first.city, first.email) == ("Acme GmbH", "", "")
    assert first.country == "DE"
    with pytest.raises(RuntimeError, match="'nobody' is no mail address"):
        tenants.billing_address(None, {"email": "nobody"}, now=NOW, by="console")


@pytest.mark.parametrize(
    ("given", "country"),
    [("at", "AT"), (" CH ", "CH"), ("", "DE"), ("Germany", None), ("EU", None)],
)
def test_a_country_is_one_of_two_letters(given, country):
    if country is None:
        with pytest.raises(RuntimeError, match=f"'{given}' is no country: write it with two"):
            tenants.billing_address(ACME.billing, {"country": given}, now=NOW, by="console")
    else:
        address = tenants.billing_address(ACME.billing, {"country": given}, now=NOW, by="console")
        assert address.country == country


def test_the_user_interface_offers_the_same_countries():
    source = (ROOT_DIR / "frontend" / "src" / "lib" / "countries.ts").read_text(encoding="utf-8")
    _, offered, _ = source.split("`")
    assert sorted(offered.split()) == sorted(COUNTRIES)
    assert EU < COUNTRIES and len(EU) == 27 and GERMANY in EU
