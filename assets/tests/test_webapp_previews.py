import base64
import importlib.util
import logging
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.main import create_app
from tests.conftest import (
    ACME,
    ACME_CARD,
    AUTH,
    CARD,
    CARD_IMAGE,
    CLOSING,
    CODE,
    CONTENT,
    COVER,
    INTERNAL_KEY,
    MINIMAL_TEMPLATE,
    bearer,
    client_of,
    template_toml,
    tenant_auth,
    tenants_for,
    write_bundle,
)

FILE = Path(__file__).resolve().parents[2] / "webapp" / "app" / "preview_requests.py"
INTERNAL = bearer(INTERNAL_KEY) | {"X-Contentgun-Tenant": ACME}
PREVIEW = {"X-Contentgun-Preview": "1"}
PNG = b"\x89PNG of the test"
COLORS = {"color-headline": "#ffffff", "color-accent": "#f2b33d"}


class NoBrowser:
    """Stands in for Chromium: draws every page as the same few bytes and keeps its HTML."""

    is_ready = True

    def __init__(self) -> None:
        self.pages: list[str] = []

    async def render_png(self, html: str, width: int, height: int, font_checks) -> bytes:
        self.pages.append(html)
        return PNG


@pytest.fixture(scope="module")
def requests():
    # By its path, because the package of the webapp is called app as well.
    spec = importlib.util.spec_from_file_location("webapp_preview_requests", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def browser(tenant_app, monkeypatch) -> NoBrowser:
    stub = NoBrowser()
    monkeypatch.setattr(tenant_app.state, "browser", stub)
    return stub


def lines_of(caplog) -> list[str]:
    return [record.getMessage() for record in caplog.records if "template=" in record.getMessage()]


async def test_a_preview_is_no_rendering_in_the_log(tenant_client, browser, caplog):
    caplog.set_level(logging.INFO, logger="app.routers.render")
    body = {"template": ACME_CARD, "headline": "Hallo"}
    for headers in (INTERNAL, INTERNAL | PREVIEW, INTERNAL | {"X-Contentgun-Preview": " "}):
        response = await tenant_client.post("/v1/render", json=body, headers=headers)
        assert (response.status_code, response.content) == (200, PNG)
    said = [line.partition(" template=")[0] for line in lines_of(caplog)]
    assert said == ["Rendering tenant=acme", "Preview tenant=acme", "Rendering tenant=acme"]


async def test_a_tenant_cannot_call_its_own_card_a_preview(tenant_client, browser):
    body = {"template": ACME_CARD, "headline": "Hallo"}
    response = await tenant_client.post(
        "/v1/render", json=body, headers=tenant_auth(ACME) | PREVIEW
    )
    assert response.status_code == 403
    assert response.json()["error"] == "The header X-Contentgun-Preview needs the internal key."
    assert browser.pages == []


async def test_a_preview_without_a_key_is_unauthorized(tenant_client, browser):
    response = await tenant_client.post("/v1/render", json={"template": CARD}, headers=PREVIEW)
    assert (response.status_code, response.json()["error"]) == (401, "Unauthorized.")


async def described(client, headers) -> tuple[list[dict], dict[str, dict]]:
    """The templates and the bundles as the webapp puts them together."""
    listed = (await client.get("/v1/templates", headers=headers)).json()
    guide = (await client.get("/v1/guide", headers=headers)).json()
    shown = {template["id"]: template for template in guide["templates"]}
    templates = [
        template
        | shown[template["id"]]
        | {"formats": [size["format"] for size in template["formats"]]}
        for template in listed["templates"]
    ]
    return templates, {bundle["name"]: bundle for bundle in guide["bundles"]}


async def test_the_service_draws_every_card_that_the_webapp_shows(tenant_client, browser, requests):
    templates, _ = await described(tenant_client, INTERNAL)
    assert {CARD, CARD_IMAGE, CODE, CONTENT, ACME_CARD} <= {entry["id"] for entry in templates}
    for template in templates:
        for fmt in template["formats"]:
            body = requests.card(template, fmt, COLORS)
            assert "image" not in body, "the built-in templates with a photo have a fallback"
            response = await tenant_client.post("/v1/render", json=body, headers=INTERNAL | PREVIEW)
            assert response.status_code == 200, response.text


async def test_the_service_draws_every_slide_that_the_webapp_shows(
    tenant_client, browser, requests
):
    templates, bundles = await described(tenant_client, INTERNAL)
    own = [template for template in templates if template["bundle"] == "demo"]
    for example in (bundles["demo"]["carousel"], None):
        bodies = requests.slides(example, own, COLORS)
        middle = 1 if example is None else 3
        assert [body["template"] for body in bodies] == [COVER, *[CONTENT] * middle, CLOSING]
        assert {body["format"] for body in bodies} == {"1:1"}
        assert bodies[1]["pagination"] == f"2/{len(bodies)}"
        assert {body["handle"] for body in bodies} == {"@contentgun"}
        for body in bodies:
            response = await tenant_client.post("/v1/render", json=body, headers=INTERNAL | PREVIEW)
            assert response.status_code == 200, response.text


async def test_a_template_without_a_photo_of_its_own_gets_a_placeholder(tmp_path, requests):
    photo = template_toml("image = true\n")
    write_bundle(tmp_path, templates={"card": MINIMAL_TEMPLATE, "moment": photo, "note": photo})
    app = create_app(tenants_for(builtin_dir=tmp_path, default_template="mini/card"))
    app.state.browser = browser = NoBrowser()
    async with client_of(app) as client:
        templates, _ = await described(client, AUTH)
        bodies = {entry["name"]: requests.card(entry, "4:5", COLORS) for entry in templates}
        assert [name for name, body in bodies.items() if "image" in body] == ["moment"]
        response = await client.post("/v1/render", json=bodies["moment"], headers=AUTH)
    assert response.status_code == 200, response.text
    assert len(browser.pages) == 1

    stripes = Image.open(BytesIO(base64.b64decode(bodies["moment"]["image"])))
    assert stripes.size == (1600, 1000)
    assert set(stripes.convert("RGB").getcolors()) == {
        (800_000, (253, 243, 224)),
        (800_000, (254, 247, 236)),
    }


def test_the_placeholder_has_a_color_even_if_the_bundle_names_none(requests):
    def colors_of(color: str) -> set:
        image = Image.open(BytesIO(requests.placeholder(color))).convert("RGB")
        return {entry for _, entry in image.getcolors()}

    gray = colors_of("#888888")
    assert gray == {(243, 243, 243), (236, 236, 236)}
    assert colors_of("rgb(1, 2, 3)") == gray
    assert colors_of("#fc0") == colors_of("#ffcc00") != gray


def test_a_slide_with_an_icon_or_a_handle_of_its_own_keeps_it(requests):
    template = {
        "id": "acme/slide",
        "name": "image-slide",
        "formats": ["4:5"],
        "fields": ["headline", "handle"],
        "samples": {"headline": "Sample", "handle": "@acme"},
        "accepts_image": True,
        "has_fallback_image": False,
        "code_sample": None,
    }
    fields = {"headline": "Eins", "handle": "@studio"}
    example = {
        "slides": [
            {"template": "acme/slide", "fields": fields, "icon_name": "rocket"},
            {"template": "acme/slide", "fields": {"headline": "Zwei"}, "icon_name": None},
        ]
    }
    first, second = requests.slides(example, [template], {})
    assert first == {
        "template": "acme/slide",
        "format": "4:5",
        "headline": "Eins",
        "handle": "@studio",
        "icon_name": "rocket",
    }
    assert (second["headline"], second["handle"]) == ("Zwei", "@acme")
    assert "image" in second


@pytest.mark.parametrize(
    "formats",
    [
        {},
        {"carousel-cover": ["1:1"], "card": ["1:1"]},
        {"carousel-cover": ["1:1"], "carousel-closing": ["4:5"]},
    ],
)
def test_without_two_slides_of_one_format_there_is_no_carousel(requests, formats):
    templates = [
        {"id": f"acme/{name}", "name": name, "formats": sizes, "samples": {}, "fields": []}
        for name, sizes in formats.items()
    ]
    assert requests.slides(None, templates, COLORS) == []
