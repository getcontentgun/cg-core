import fcntl
import logging
from collections import defaultdict
from dataclasses import replace

import httpx
import pytest

from app.main import ROUTERS
from app.store import YEAR, Brand, Subscription, User
from app.tenants_file import LOCK_FILE
from tests.conftest import (
    ACME,
    ADMIN,
    NOW,
    REFUSAL,
    SAMPLES,
    SOLO,
    STUDIO,
    USER,
    key_hash,
    running,
    signed_in,
)

AGREEMENT = {
    "plan": "corporate",
    "period": "year",
    "price_cents": 129000,
    "starts_on": "2027-02-01",
    "free_months": 1,
}
ADMIN_PATHS = ("/api/tenants", "/api/plans")
FRESH = {
    "name": "fresh",
    "company": " Fresh GmbH ",
    "owner_name": "Alex Fresh",
    "owner_email": "Alex@Fresh.example",
    "agreement": AGREEMENT,
    "modules": ["publish", "transcribe", "api"],
}
BILLING = {
    "company": "Acme AG",
    "addition": "",
    "street": "Main Street 2",
    "zip": "12345",
    "city": "Town",
    "country": "DE",
    "vat_id": "",
    "email": "AP@acme.example",
}
CHANGED = {"email": " Team@acme.example", "new_email": "Ada@New.example ", "name": " Ada New"}
# Every change that another service has to learn about, and what it makes of the tenant.
RELOADING = {
    "bundles": (
        ("PUT", "bundles", {"bundles": ["acme"], "default_template": "acme/quote"}),
        {"brands": (Brand("acme"),), "default_template": "acme/quote"},
    ),
    "module": (("PUT", "modules/publish", {"on": False}), {"publish": False}),
    "lock": (("PUT", "lock", {"locked": True}), {"locked_at": NOW}),
    "add-user": (
        ("POST", "users", {"email": " Kim@Acme.example", "name": "Kim Acme "}),
        {"users": (*ACME.users, User("kim@acme.example", "Kim Acme", "owner", NOW))},
    ),
    "change-user": (
        ("POST", "users/change", CHANGED),
        {"users": (User("ada@new.example", "Ada New", "owner", NOW), ACME.users[1])},
    ),
    "remove-user": (
        ("POST", "users/remove", {"email": "max@acme.example"}),
        {"users": ACME.users[:1]},
    ),
}


async def ask(client, name, change):
    method, path, body = change
    return await client.request(method, f"/api/tenants/{name}/{path}", json=body)


# Every route that somebody has to sign in for. Stripe proves with a signature who it is.
OPEN = {"/health", "/api/login", "/api/login/code", "/api/logout", "/webhooks/stripe"}
CLOSED = [
    (method, route.path)
    for router in ROUTERS
    for route in router.routes
    for method in route.methods
    if route.path not in OPEN
]
FOR_ADMINS = [(method, path) for method, path in CLOSED if path.startswith(ADMIN_PATHS)]
FOR_USERS = sorted(set(CLOSED) - set(FOR_ADMINS) - {("GET", "/api/me")})


async def answers_of(client, routes):
    """What each route says to a request that it must not even look at."""
    values = defaultdict(lambda: "1", name="acme", module="api")
    found = {}
    for method, path in routes:
        response = await client.request(method, path.format_map(values), json={})
        found[method, path] = (response.status_code, response.json()["error"])
    return found


async def test_every_route_but_the_login_needs_a_session(config, assets):
    async with running(config) as client:
        found = await answers_of(client, CLOSED)
    assert len(found) == 26
    assert set(found.values()) == {(401, "Unauthorized.")}, found


async def test_a_user_gets_nowhere_that_is_for_the_admin(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        found = await answers_of(client, FOR_ADMINS)
    assert len(found) == 19
    assert set(found.values()) == {(403, "Only an admin may do that.")}, found
    assert (filled.tenants(), assets.loaded, assets.asked) == (list(SAMPLES), [], [])


async def test_an_admin_who_is_no_user_has_no_tenant_of_their_own(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        found = await answers_of(client, FOR_USERS)
    assert len(found) == 6
    assert set(found.values()) == {(403, "Only a user of a tenant may do that.")}, found


async def test_the_account_is_for_the_owner(config, filled, assets, outbox):
    guest = User("guest@acme.example", "", "guest", NOW)
    filled.add_user("acme", guest)
    async with signed_in(config, outbox, guest.email) as client:
        found = await answers_of(client, [route for route in FOR_USERS if "account" in route[1]])
        templates = await client.get("/api/templates")
    assert len(found) == 2
    assert set(found.values()) == {(403, "Only an owner may do that.")}, found
    assert templates.status_code == 200


async def test_the_list_has_all_but_the_hashes(config, filled, outbox):
    async with signed_in(config, outbox) as client:
        listed = await client.get("/api/tenants")
        acme = await client.get("/api/tenants/acme")
    assert [tenant["name"] for tenant in listed.json()] == ["acme", "studio", "solo"]
    assert [tenant["status"] for tenant in listed.json()] == ["active", "no bundle", "locked"]
    assert "sha256" not in listed.text
    assert listed.json()[0] == acme.json()
    assert acme.json() == {
        "name": "acme",
        "company": "Acme GmbH",
        "status": "active",
        "modules": ["api", "publish", "transcribe"],
        "bundles": ["acme", "acme-events"],
        "default_template": "acme/card",
        "users": [
            {
                "email": "team@acme.example",
                "name": "Ada Acme",
                "role": "owner",
                "created_at": NOW,
            },
            {"email": "max@acme.example", "name": "", "role": "owner", "created_at": NOW},
        ],
        "domains": ["acme.example", "events.acme.example"],
        "has_key": True,
        "subscription": {
            "plan": "corporate",
            "period": "month",
            "price_cents": 9900,
            "starts_on": "2027-01-01",
            "free_months": 2,
            "ends_on": None,
        },
        "billing": {
            "company": "Acme GmbH",
            "addition": "",
            "street": "Main Street 1",
            "zip": "12345",
            "city": "Town",
            "country": "DE",
            "vat_id": "",
            "email": "ap@acme.example",
            "changed_at": NOW,
            "changed_by": "console",
        },
        "payment": None,
    }


async def test_the_plans_are_those_of_the_catalog(config, filled, outbox):
    async with signed_in(config, outbox) as client:
        plans = (await client.get("/api/plans")).json()
    assert [plan["name"] for plan in plans] == ["creative", "corporate", "agency"]
    assert plans[2] == {
        "name": "agency",
        "title": "Agency",
        "price_month_cents": 29900,
        "price_year_cents": 299000,
        "brands": None,
        "users": 10,
        "renderings": 10000,
        "transcribe": True,
        "publish": True,
        "api": True,
    }


async def test_a_new_tenant_comes_with_its_key_once(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        added = await client.post("/api/tenants", json=FRESH)
        shown = await client.get("/api/tenants/fresh")
    fresh = filled.tenant("fresh")
    key = added.json()["key"]
    assert fresh.api_keys == (key_hash(key),)
    assert (fresh.company, fresh.modules) == ("Fresh GmbH", {"publish", "transcribe", "api"})
    assert fresh.users == (User("alex@fresh.example", "Alex Fresh", "owner", NOW),)
    assert fresh.subscription == Subscription("corporate", YEAR, 129000, "2027-02-01", 1, None)
    assert added.json()["tenant"] == shown.json()
    assert shown.json()["status"] == "no bundle"
    assert key not in shown.text
    assert added.headers["Cache-Control"] == "no-store"
    assert b"[tenants.fresh]" in assets.loaded[-1]


async def test_a_new_tenant_without_the_api_has_no_key(config, filled, outbox):
    async with signed_in(config, outbox) as client:
        added = await client.post("/api/tenants", json=FRESH | {"modules": ["publish"]})
    assert added.json()["key"] is None
    assert (filled.tenant("fresh").modules, filled.tenant("fresh").api_keys) == ({"publish"}, ())


@pytest.mark.parametrize(
    ("changes", "status_code", "code"),
    [
        ({"name": "acme"}, 409, "name_taken"),
        ({"name": "Fresh GmbH"}, 400, "invalid_name"),
        ({"owner_email": "max@acme.example"}, 409, "email_taken"),
        ({"owner_email": "alex"}, 400, "invalid_email"),
        ({"company": "  "}, 400, None),
        ({"modules": ["everything"]}, 400, None),
        ({"agreement": AGREEMENT | {"plan": "gold"}}, 400, "invalid_plan"),
        ({"agreement": AGREEMENT | {"starts_on": "1.2.2027"}}, 400, "invalid_day"),
        ({"agreement": AGREEMENT | {"ends_on": "2027-01-31"}}, 400, "invalid_end"),
        ({"agreement": AGREEMENT | {"price_cents": -1}}, 400, None),
        ({"default_template": "acme/card"}, 400, None),
    ],
)
async def test_a_tenant_that_cannot_be_is_refused(
    config, filled, assets, outbox, changes, status_code, code
):
    async with signed_in(config, outbox) as client:
        response = await client.post("/api/tenants", json=FRESH | changes)
    assert (response.status_code, response.json().get("code")) == (status_code, code)
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])


async def test_the_key_of_a_tenant_that_was_not_added_is_never_shown(
    config, filled, assets, outbox
):
    assets.answers = [409]
    async with signed_in(config, outbox) as client:
        response = await client.post("/api/tenants", json=FRESH)
    assert response.json() == {
        "ok": False,
        "error": f"contentgun-assets refused the change. {REFUSAL}",
        "code": "not_made",
    }
    assert filled.tenants() == list(SAMPLES)


@pytest.mark.parametrize("name", RELOADING)
async def test_a_change_is_loaded_and_comes_back(config, filled, assets, outbox, name, caplog):
    caplog.set_level(logging.INFO)
    change, expected = RELOADING[name]
    async with signed_in(config, outbox) as client:
        response = await ask(client, "acme", change)
        shown = await client.get("/api/tenants/acme")
    assert (response.status_code, response.json()) == (200, shown.json())
    assert filled.tenant("acme") == replace(ACME, **expected)
    assert assets.loaded == [config.tenants_file.read_bytes()]
    assert "tenant=acme by a…@contentgun.example" in caplog.text
    assert "@acme.example" not in caplog.text


@pytest.mark.parametrize("name", RELOADING)
@pytest.mark.parametrize(
    ("answers", "message"),
    [
        ([409], f"contentgun-assets refused the change. {REFUSAL}"),
        ([503], f"contentgun-assets could not reload. {REFUSAL} Nothing was changed."),
        (
            [httpx.ReadTimeout("")],
            "contentgun-assets did not answer in time. Nothing was changed.",
        ),
    ],
)
async def test_a_change_that_is_not_loaded_is_not_made(
    config, filled, assets, outbox, name, answers, message
):
    before = config.tenants_file.read_bytes()
    assets.answers = list(answers)
    async with signed_in(config, outbox) as client:
        response = await ask(client, "acme", RELOADING[name][0])
    assert response.status_code == 409
    assert response.json() == {"ok": False, "error": message, "code": "not_made"}
    assert (filled.tenants(), config.tenants_file.read_bytes()) == (list(SAMPLES), before)


async def test_a_locked_tenant_is_let_in_again(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        response = await ask(client, "solo", ("PUT", "lock", {"locked": False}))
    assert response.json()["status"] == "active"
    assert filled.tenant("solo") == replace(SOLO, locked_at=None)
    assert b"team@solo.example" in assets.loaded[-1]


async def test_a_new_key_takes_the_place_of_the_old_one(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        response = await client.post("/api/tenants/acme/key")
        without_the_api = await client.post("/api/tenants/studio/key")
    key = response.json()["key"]
    assert filled.tenant("acme").api_keys == (key_hash(key),)
    assert response.json()["tenant"]["has_key"]
    assert (without_the_api.status_code, without_the_api.json()["code"]) == (409, "api_off")
    assert filled.tenant("studio") == STUDIO


async def test_what_the_other_services_have_no_use_for_loads_nothing(
    config, filled, assets, outbox
):
    async with signed_in(config, outbox) as client:
        company = await ask(client, "acme", ("PUT", "company", {"company": " Acme AG "}))
        plan = await ask(
            client, "acme", ("PUT", "plan", AGREEMENT | {"ends_on": "2028-01-31", "free_months": 0})
        )
        billing = await ask(client, "acme", ("PUT", "billing", BILLING))
    assert company.json()["company"] == "Acme AG"
    assert plan.json()["subscription"] == AGREEMENT | {"ends_on": "2028-01-31", "free_months": 0}
    assert billing.json()["billing"] == BILLING | {
        "email": "ap@acme.example",
        "changed_at": NOW,
        "changed_by": ADMIN,
    }
    acme = filled.tenant("acme")
    assert (acme.modules, assets.loaded) == (ACME.modules, [])


async def test_a_country_is_one_of_two_letters(config, filled, outbox):
    async with signed_in(config, outbox) as client:
        changes = [{"country": country} for country in ("at", "", "Germany", "XX")]
        answers = [
            await ask(client, "acme", ("PUT", "billing", BILLING | change)) for change in changes
        ]
    assert [answer.json()["billing"]["country"] for answer in answers[:2]] == ["AT", "DE"]
    assert [(answer.status_code, answer.json()["code"]) for answer in answers[2:]] == [
        (400, "invalid_country")
    ] * 2


async def test_an_agreement_without_an_end_takes_the_end_away(config, filled, outbox):
    async with signed_in(config, outbox) as client:
        await ask(client, "acme", ("PUT", "plan", AGREEMENT | {"ends_on": "2028-01-31"}))
        plan = await ask(client, "acme", ("PUT", "plan", AGREEMENT))
    assert plan.json()["subscription"]["ends_on"] is None


async def test_the_plan_limits_the_users(config, filled, assets, outbox):
    creative = AGREEMENT | {"plan": "creative"}
    async with signed_in(config, outbox) as client:
        await ask(client, "studio", ("PUT", "plan", creative))
        refused = await ask(
            client, "studio", ("POST", "users", {"email": "a@b.example", "name": ""})
        )
        named = await ask(
            client, "studio", ("POST", "users", {"email": "team@studio.example", "name": "Ada"})
        )
    assert (refused.status_code, refused.json()["code"], refused.json()["limit"]) == (
        409,
        "user_limit",
        1,
    )
    assert [user["name"] for user in named.json()["users"]] == ["Ada"]
    assert assets.loaded == []


async def test_an_address_of_somebody_else_is_no_new_one(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        refused = [
            await ask(client, "acme", ("POST", "users/change", CHANGED | change))
            for change in (
                {"new_email": "max@acme.example"},
                {"new_email": "team@studio.example"},
                {"new_email": "ada"},
                {"email": "team@studio.example"},
            )
        ]
    assert [(answer.status_code, answer.json()["code"]) for answer in refused] == [
        (409, "email_taken"),
        (409, "email_taken"),
        (400, "invalid_email"),
        (409, "unknown_user"),
    ]
    assert [answer.json().get("tenant") for answer in refused[:2]] == ["acme", "studio"]
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])


async def test_a_new_name_alone_loads_nothing(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        change = CHANGED | {"new_email": USER, "name": ""}
        renamed = await ask(client, "acme", ("POST", "users/change", change))
    assert renamed.json()["users"][0] == {
        "email": USER,
        "name": "",
        "role": "owner",
        "created_at": NOW,
    }
    assert assets.loaded == []


async def test_two_changes_at_once_are_one_too_many(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        with (config.data_dir / LOCK_FILE).open("w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            response = await ask(client, "acme", RELOADING["lock"][0])
    assert (response.status_code, response.json()["code"]) == (409, "busy")
    assert filled.tenants() == list(SAMPLES)


async def test_the_bundles_are_those_of_contentgun_assets(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        response = await client.get("/api/tenants/acme/bundles")
    assert response.json() == assets.bundles
    assert assets.asked == ["/v1/admin/tenants/acme/bundles"]


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (404, f"contentgun-assets has no bundles. {REFUSAL}"),
        (httpx.ReadTimeout(""), "contentgun-assets did not answer in time."),
        (httpx.ConnectError("refused"), "contentgun-assets cannot be reached: refused."),
    ],
)
async def test_bundles_that_are_not_to_be_had_are_no_error_of_the_webapp(
    config, filled, assets, outbox, answer, message
):
    assets.answers = [answer]
    async with signed_in(config, outbox) as client:
        response = await client.get("/api/tenants/acme/bundles")
    assert response.status_code == 502
    assert response.json() == {"ok": False, "error": message, "code": "no_bundles"}


async def test_an_unknown_tenant_is_named_as_such_everywhere(config, filled, assets, outbox):
    changes = [change for change, _ in RELOADING.values()]
    changes += [("GET", "bundles", None), ("PUT", "plan", AGREEMENT), ("PUT", "billing", BILLING)]
    changes += [("PUT", "company", {"company": "Nobody"}), ("POST", "key", None)]
    async with signed_in(config, outbox) as client:
        answers = [await client.get("/api/tenants/nobody")]
        answers += [await ask(client, "nobody", change) for change in changes]
    assert {(answer.status_code, answer.json()["code"]) for answer in answers} == {
        (404, "unknown_tenant")
    }
    assert (assets.loaded, assets.asked) == ([], [])
