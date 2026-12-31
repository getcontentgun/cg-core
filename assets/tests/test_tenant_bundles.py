import pytest

from app.main import create_app
from tests.conftest import (
    ACME,
    BUILTIN_DIR,
    CARD,
    INTERNAL_KEY,
    MINIMAL_TEMPLATE,
    SOLO,
    SOLO_CARD,
    STUDIO_CARD,
    bearer,
    client_of,
    tenant_auth,
    tenants_for,
    write_bundle,
    write_tenants,
)

INTERNAL = bearer(INTERNAL_KEY)


def path_of(tenant: str) -> str:
    return f"/v1/admin/tenants/{tenant}/bundles"


@pytest.fixture
def folders(tmp_path):
    return write_tenants(tmp_path)


@pytest.fixture
async def client(folders):
    bundles, tenants_file = folders
    app = create_app(
        tenants_for(bundles_dir=bundles, tenants_file=tenants_file, internal_key=INTERNAL_KEY)
    )
    async with client_of(app) as instance:
        yield instance


async def bundles_of(client, tenant: str) -> dict[str, dict]:
    response = await client.get(path_of(tenant), headers=INTERNAL)
    assert response.status_code == 200, response.text
    return {bundle["name"]: bundle for bundle in response.json()["bundles"]}


async def test_the_bundles_of_a_tenant_need_the_internal_key(client):
    for headers in ({}, tenant_auth(ACME), bearer("nope")):
        response = await client.get(path_of(ACME), headers=headers)
        assert (response.status_code, response.json()["error"]) == (401, "Unauthorized.")


async def test_a_bundle_that_the_tenant_does_not_see_yet_is_listed(client, folders):
    bundles, _ = folders
    write_bundle(
        bundles / SOLO,
        "solo-extra",
        templates={"quote": MINIMAL_TEMPLATE, "card": MINIMAL_TEMPLATE},
    )
    assert (await client.post("/v1/admin/reload", headers=INTERNAL)).status_code == 200
    seen = (await client.get("/v1/templates", headers=tenant_auth(SOLO))).json()["bundles"]
    listed = await bundles_of(client, SOLO)
    assert [bundle["name"] for bundle in seen] == ["solo-cards"]
    assert list(listed) == ["solo-cards", "solo-extra", "demo"]
    assert listed["solo-cards"] == {
        "name": "solo-cards",
        "builtin": False,
        "colors": {},
        "templates": [SOLO_CARD],
    }
    assert listed["solo-extra"]["templates"] == ["solo-extra/card", "solo-extra/quote"]


async def test_the_built_in_bundles_are_marked_and_nobody_elses_are_there(client):
    listed = await bundles_of(client, ACME)
    builtin = {name for name, bundle in listed.items() if bundle["builtin"]}
    assert builtin == {folder.parent.name for folder in BUILTIN_DIR.glob("*/bundle.toml")}
    assert CARD in listed["demo"]["templates"]
    assert listed["demo"]["colors"]["color-background"] == "#1e2a36"
    assert STUDIO_CARD.split("/")[0] not in listed


async def test_an_unknown_tenant_is_named_as_such(client):
    response = await client.get(path_of("nobody"), headers=INTERNAL)
    assert (response.status_code, response.json()) == (
        404,
        {"ok": False, "error": "No tenant is called 'nobody'."},
    )
