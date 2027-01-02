import asyncio
import base64
import logging
import shutil

import httpx
import pytest

from app import previews
from app.assets import CATALOG_SECONDS
from tests.conftest import (
    REFUSAL,
    USER,
    VIDEO,
    Clock,
    running,
    sign_in,
    signed_in,
)

CARD = "/api/previews/acme/card/4x5"
KEPT = "private, max-age=31536000, immutable"


def pictures_of(config):
    folder = config.data_dir / previews.FOLDER
    return sorted(str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file())


async def until(condition):
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0)


async def test_a_picture_is_drawn_once_and_kept(config, filled, assets, outbox, caplog):
    caplog.set_level(logging.INFO)
    for _ in range(2):
        async with signed_in(config, outbox, USER) as client:
            pictures = [await client.get(f"{CARD}?revision=a1") for _ in range(2)]
            for picture in pictures:
                assert (picture.status_code, picture.content) == (200, b"picture 1")
                assert picture.headers["Content-Type"] == "image/png"
                assert picture.headers["Cache-Control"] == KEPT
    body = {"template": "acme/card", "format": "4:5", "headline": "A card", "handle": "@acme"}
    assert assets.drawn == [("acme", body)]
    assert pictures_of(config) == ["acme/acme/a1/card_4x5.png"]
    assert "Drew a picture tenant=acme template=acme/card" in caplog.text


async def test_the_admin_sees_the_pictures_of_any_tenant(config, filled, assets, outbox):
    async with signed_in(config, outbox) as client:
        card = await client.get("/api/tenants/solo/previews/acme/card/1x1")
        slide = await client.get("/api/tenants/solo/slides/acme/3")
    assert (card.status_code, slide.status_code) == (200, 200)
    assert [tenant for tenant, _ in assets.drawn] == ["solo", "solo"]
    assert pictures_of(config) == ["solo/acme/a1/_slide_3.png", "solo/acme/a1/card_1x1.png"]


async def test_a_slide_has_its_text_its_number_and_its_icon(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        assert (await client.get("/api/slides/acme/2")).content == b"picture 1"
    assert assets.drawn[0][1] == {
        "template": "acme/carousel-content",
        "format": "1:1",
        "headline": "Slide 2",
        "pagination": "2/3",
        "handle": "@acme",
        "icon_name": "rocket",
    }


async def test_a_card_for_a_photo_gets_one(config, filled, assets, outbox):
    async with signed_in(config, outbox, USER) as client:
        await client.get("/api/previews/acme/card-image/4x5")
        assets.templates[2]["has_fallback_image"] = True
        shutil.rmtree(config.data_dir / previews.FOLDER)
    async with signed_in(config, outbox, USER) as client:
        await client.get("/api/previews/acme/card-image/4x5")
    (_, with_one), (_, without) = assets.drawn
    assert base64.b64decode(with_one["image"]).startswith(b"\x89PNG")
    assert "image" not in without


async def test_a_video_template_has_a_still_that_nobody_draws(config, filled, assets, outbox):
    assets.videos = [VIDEO]
    path = "/api/previews/acme/talking-head/9x16"
    async with signed_in(config, outbox, USER) as client:
        still = await client.get(f"{path}?revision=a1")
        old = await client.get(f"{path}?revision=a0")
        assets.answers = [404]
        failed = await client.get(path)
    assert (still.status_code, still.content) == (200, b"still")
    assert still.headers["Content-Type"] == "image/jpeg"
    assert (still.headers["Cache-Control"], old.headers["Cache-Control"]) == (KEPT, "no-store")
    assert (failed.status_code, failed.json()["code"]) == (502, "no_preview")
    assert (assets.drawn, pictures_of(config)) == ([], [])


@pytest.mark.parametrize(
    "path",
    [
        "previews/acme/card/9x16",
        "previews/acme/card/4:5",
        "previews/acme/nothing/4x5",
        "previews/studio/card/4x5",
        "previews/acme/_slide_1/4x5",
        "slides/acme/0",
        "slides/acme/4",
        "slides/acme-events/1",
        "slides/studio/1",
    ],
)
async def test_what_the_tenant_does_not_have_has_no_picture(config, filled, assets, outbox, path):
    async with signed_in(config, outbox, USER) as client:
        response = await client.get(f"/api/{path}")
    assert (response.status_code, response.json()["error"]) == (404, "Not found.")
    assert assets.drawn == []


async def test_one_picture_is_drawn_at_a_time_and_none_of_them_twice(
    config, filled, assets, outbox
):
    assets.may_draw.clear()
    async with signed_in(config, outbox, USER) as client:
        paths = [CARD, CARD, "/api/previews/acme/card/1x1", "/api/slides/acme/1", CARD]
        asked = [asyncio.create_task(client.get(path)) for path in paths]
        await until(lambda: assets.drawing)
        await asyncio.sleep(0.05)
        assert len(assets.drawn) == 1
        # FakeAssets fails as soon as a second one comes while it draws.
        assets.may_draw.set()
        answers = await asyncio.gather(*asked)
    assert {answer.status_code for answer in answers} == {200}
    assert len({answer.content for answer in answers}) == len(assets.drawn) == 3


async def test_a_change_of_the_bundle_draws_it_anew(config, filled, assets, outbox):
    clock = Clock()
    async with signed_in(config, outbox, USER, clock=clock) as client:
        for path in (CARD, "/api/slides/acme/1", "/api/previews/acme-events/card/4x5"):
            await client.get(path)
        assets.guide[0]["revision"] = "a2"
        clock.advance(CATALOG_SECONDS)
        new = await client.get(f"{CARD}?revision=a1")
        assert len(pictures_of(config)) == 2
        same = await client.get(f"{CARD}?revision=a2")
    assert new.content == same.content == b"picture 4"
    # The page still has the old revision in the address, and the browser must not keep it there.
    assert (new.headers["Cache-Control"], same.headers["Cache-Control"]) == ("no-store", KEPT)
    assert pictures_of(config) == ["acme/acme-events/e1/card_4x5.png", "acme/acme/a2/card_4x5.png"]


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (400, f"contentgun-assets has no picture. {REFUSAL}"),
        (httpx.ReadTimeout(""), "contentgun-assets did not answer in time."),
    ],
)
async def test_a_picture_that_cannot_be_drawn_is_tried_again(
    config, filled, assets, outbox, caplog, answer, message
):
    async with signed_in(config, outbox, USER) as client:
        await client.get("/api/templates")
        assets.answers = [answer]
        failed = await client.get(CARD)
        assert pictures_of(config) == []
        after = await client.get(CARD)
    assert failed.status_code == 502
    assert failed.json() == {"ok": False, "error": message, "code": "no_preview"}
    assert after.status_code == 200
    assert f"No picture previews/acme/acme/a1/card_4x5.png: {message}" in caplog.text


async def test_who_waits_too_long_finds_the_picture_later(
    config, filled, assets, outbox, monkeypatch
):
    monkeypatch.setattr(previews, "WAIT_S", 0.01)
    assets.may_draw.clear()
    async with signed_in(config, outbox, USER) as client:
        early = await client.get(CARD)
        assert (early.status_code, early.headers["Retry-After"]) == (503, "5")
        assert early.json()["error"] == "The picture is not drawn yet."
        assets.may_draw.set()
        await until(lambda: pictures_of(config))
        assert (await client.get(CARD)).content == b"picture 1"
    assert len(assets.drawn) == 1


async def test_a_full_disk_still_shows_the_picture(
    config, filled, assets, outbox, caplog, monkeypatch
):
    def full(path, picture):
        raise OSError("No space left on device")

    monkeypatch.setattr(previews, "_keep", full)
    async with signed_in(config, outbox, USER) as client:
        assert (await client.get(CARD)).content == b"picture 1"
    assert "A picture cannot be kept: No space left on device" in caplog.text


async def test_the_service_stops_in_the_middle_of_a_picture(config, filled, assets, outbox):
    assets.may_draw.clear()
    async with running(config, clock=Clock()) as client:
        await sign_in(client, outbox, USER)
        asked = asyncio.create_task(client.get(CARD))
        await until(lambda: assets.drawing)
        asked.cancel()
    assert pictures_of(config) == []


async def test_a_start_deletes_the_pictures_of_tenants_that_are_gone(config, filled):
    folder = config.data_dir / previews.FOLDER
    for name in ("acme", "gone"):
        (folder / name / "bundle" / "revision").mkdir(parents=True)
        (folder / name / "bundle" / "revision" / "card.png").write_bytes(b"picture")
    async with running(config):
        assert pictures_of(config) == ["acme/bundle/revision/card.png"]
