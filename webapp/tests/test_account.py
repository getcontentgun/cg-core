import logging

import pytest

from app.store import BillingAddress
from tests.conftest import ACME, NOW, SAMPLES, USER, signed_in

BILLING = {
    "company": " Acme AG ",
    "addition": "Accounting",
    "street": "Main Street 2",
    "zip": "12345",
    "city": "Town",
    "country": "DE",
    "vat_id": "DE123",
    "email": "AP@acme.example",
}


async def test_an_owner_sees_the_team_the_plan_and_the_billing_address(config, filled, outbox):
    async with signed_in(config, outbox, USER) as client:
        account = await client.get("/api/account")
    assert account.headers["Cache-Control"] == "no-store"
    assert "sha256" not in account.text
    seen = account.json()
    assert [user["email"] for user in seen.pop("users")] == [user.email for user in ACME.users]
    assert (seen["plan"]["title"], seen["plan"]["users"]) == ("Corporate", 5)
    assert seen["subscription"]["price_cents"] == 9900
    assert seen["billing"]["street"] == "Main Street 1"
    assert {key: seen[key] for key in ("company", "domains", "bundles")} == {
        "company": "Acme GmbH",
        "domains": ["acme.example", "events.acme.example"],
        "bundles": ["acme", "acme-events"],
    }


async def test_an_account_can_have_neither_a_plan_nor_an_address(config, filled, outbox):
    async with signed_in(config, outbox, "team@studio.example") as client:
        seen = (await client.get("/api/account")).json()
    assert (seen["plan"], seen["subscription"], seen["billing"]) == (None, None, None)


async def test_an_owner_changes_the_billing_address(config, filled, assets, outbox, caplog):
    caplog.set_level(logging.INFO)
    async with signed_in(config, outbox, USER) as client:
        changed = await client.put("/api/account/billing", json=BILLING)
        assert (await client.get("/api/account")).json() == changed.json()
    expected = BILLING | {"company": "Acme AG", "email": "ap@acme.example"}
    address = BillingAddress(**expected, changed_at=NOW, changed_by=USER)
    acme, *others = filled.tenants()
    assert (acme.billing, others) == (address, list(SAMPLES[1:]))
    assert assets.loaded == []
    assert "change_billing tenant=acme by t…@acme.example" in caplog.text
    assert USER not in caplog.text


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"email": "accounting"}, "invalid_email"),
        ({"country": "Germany"}, "invalid_country"),
        ({"company": "a" * 201}, None),
        ({"to": ""}, None),
    ],
)
async def test_a_billing_address_that_cannot_be_is_refused(config, filled, outbox, change, code):
    async with signed_in(config, outbox, USER) as client:
        response = await client.put("/api/account/billing", json=BILLING | change)
    assert (response.status_code, response.json().get("code")) == (400, code)
    assert filled.tenants() == list(SAMPLES)
