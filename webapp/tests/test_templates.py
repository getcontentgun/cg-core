import asyncio

import httpx
import pytest

from app import tenants
from app.assets import CATALOG_SECONDS
from tests.conftest import (
    CAROUSEL_NAMES,
    EXAMPLE,
    REFUSAL,
    STUDIO,
    USER,
    VIDEO,
    Clock,
    signed_in,
    template_of,
)

ASKED = ["/v1/guide acme", "/v1/templates acme"]


async def test_a_user_sees_the_templates_of_their_brands(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        response = await client.get("/api/templates")
    assert (response.status_code, response.headers["Cache-Control"]) == (200, "no-store")
    # In the order in which the tenant has its bundles, not the one of contentgun-assets.
    acme, events = response.json()
    assert (acme["name"], acme["title"], acme["revision"]) == ("acme", "", "a1")
    assert (events["name"], events["title"], events["carousel"]) == ("acme-events", "Events", None)
    assert [template["id"] for template in events["templates"]] == ["acme-events/card"]
    names = ["card", "card-image", *CAROUSEL_NAMES]
    assert [template["name"] for template in acme["templates"]] == names
    known = template_of("acme/card", formats=["4:5", "1:1"], wants_photo=False, is_video=False)
    del known["bundle"]
    assert acme["templates"][0] == known
    assert [template["wants_photo"] for template in acme["templates"][:2]] == [False, True]
    assert acme["carousel"] == {
        "prompt": EXAMPLE["prompt"],
        "format": "1:1",
        "slides": ["Slide 1", "Slide 2", "Slide 3"],
    }


async def test_a_video_template_comes_after_the_others_of_its_brand(config, filled, assets, outbox):
    assets.videos = [VIDEO]
    async with signed_in(config, outbox, USER) as client:
        acme, events = (await client.get("/api/templates")).json()
    *others, video = acme["templates"]
    assert (video["id"], video["is_video"]) == ("acme/talking-head", True)
    assert (video["formats"], video["samples"]) == (["9:16"], {"title": "A title"})
    assert (video["fields"], video["required"]) == (["title"], ["title"])
    assert not any(template["is_video"] for template in others + events["templates"])


async def test_the_admin_sees_those_of_any_tenant(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        shown = await client.get("/api/tenants/acme/templates")
        await client.get("/api/tenants/solo/templates")
        unknown = await client.get("/api/tenants/nobody/templates")
    async with signed_in(config, outbox, USER) as client:
        assert (await client.get("/api/templates")).json() == shown.json()
    assert sorted(assets.asked[:2]) == ASKED
    assert sorted(assets.asked[2:4]) == ["/v1/guide solo", "/v1/templates solo"]
    assert (unknown.status_code, unknown.json()["code"]) == (404, "unknown_tenant")


async def test_a_tenant_without_a_bundle_sees_what_there_is(config, filled, assets, outbox):
    async with signed_in(config, outbox, STUDIO.users[0].email) as client:
        brands = (await client.get("/api/templates")).json()
    assert [(brand["name"], brand["title"]) for brand in brands] == [
        ("acme", ""),
        ("acme-events", ""),
    ]


async def test_the_carousel_of_a_bundle_without_an_example_is_made_of_its_templates(
    config, filled, assets, outbox
):
    assets.guide[0]["carousel"] = None
    async with signed_in(config, outbox, USER) as client:
        acme, _ = (await client.get("/api/templates")).json()
    assert acme["carousel"] == {
        "prompt": None,
        "format": "1:1",
        "slides": [f"A {name}" for name in CAROUSEL_NAMES],
    }


async def test_a_whole_page_asks_once(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        paths = ["/api/templates", "/api/previews/acme/card/4x5", "/api/slides/acme/1"]
        answers = await asyncio.gather(*(client.get(path) for path in paths))
    assert {answer.status_code for answer in answers} == {200}
    assert sorted(assets.asked) == ASKED


async def test_the_templates_are_asked_for_again_after_a_while(config, filled, assets, outbox):
    clock = Clock()
    async with signed_in(config, outbox, USER, clock=clock) as client:
        await client.get("/api/templates")
        clock.advance(CATALOG_SECONDS - 1)
        await client.get("/api/templates")
        assert sorted(assets.asked) == ASKED
        clock.advance(1)
        await client.get("/api/templates")
        assert len(assets.asked) == 4
        # A bundle that was just given or taken shows at once.
        tenants.make(tenants.restrict("acme", ["acme"]), filled, config)
        await client.get("/api/templates")
        assert len(assets.asked) == 6


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (503, f"contentgun-assets has no templates. {REFUSAL}"),
        (httpx.ReadTimeout(""), "contentgun-assets did not answer in time."),
        (httpx.ConnectError("refused"), "contentgun-assets cannot be reached: refused."),
    ],
)
async def test_templates_that_are_not_to_be_had_are_asked_for_again(
    config, filled, assets, outbox, caplog, answer, message
):
    assets.answers = [answer]
    async with signed_in(config, outbox, USER) as client:
        failed = await client.get("/api/templates")
        after = await client.get("/api/templates")
    assert failed.status_code == 502
    assert failed.json() == {"ok": False, "error": message, "code": "no_templates"}
    assert after.status_code == 200
    # The page only says that there are none.
    assert caplog.text.count(f"No templates tenant=acme: {message}") == 1


async def test_an_answer_that_the_webapp_does_not_know_is_no_crash(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        for changed in ({"templates": [{"id": "acme/card"}]}, {"guide": [{"name": "acme"}]}):
            for name, value in changed.items():
                setattr(assets, name, value)
            response = await client.get("/api/templates")
            assert response.status_code == 502
            assert response.json()["error"] == "contentgun-assets gave an unknown answer."
