import base64

import pytest

from app.main import create_app
from app.templating import TemplateRegistry
from tests.conftest import (
    ACME,
    ACME_CARD,
    AUTH,
    BUILTIN_DIR,
    BUNDLE,
    CARD_IMAGE,
    CLOSING,
    CODE,
    CONTENT,
    COVER,
    INTERNAL_KEY,
    SOLO,
    SOLO_CARD,
    bearer,
    client_of,
    image_base64,
    registry_of,
    tenant_auth,
    tenants_for,
    write_tenants,
    write_video,
)

SAMPLE = TemplateRegistry.load(BUILTIN_DIR).get(CODE).code_sample
CODE_SAMPLE = {
    "code": SAMPLE.code,
    "language": SAMPLE.language,
    "line_numbers": SAMPLE.line_numbers,
    "highlight_lines": list(SAMPLE.highlight_lines),
}


PICTURE = "/v1/guide/pictures/acme-brand/talking-head"


@pytest.fixture
async def video_client(tmp_path):
    bundles, tenants_file = write_tenants(tmp_path)
    write_video(bundles / ACME / "acme-brand")
    async with client_of(
        create_app(tenants_for(bundles_dir=bundles, tenants_file=tenants_file))
    ) as client:
        yield client


async def test_the_guide_needs_a_key(client):
    response = await client.get("/v1/guide")
    assert response.status_code == 401
    assert response.json() == {"ok": False, "error": "Unauthorized."}


async def test_the_guide_lists_every_template_with_its_samples(client, app):
    response = await client.get("/v1/guide", headers=AUTH)
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["templates"] == [
        {
            "id": spec.id,
            "bundle": spec.bundle,
            "description": spec.description,
            "accepts_image": spec.accepts_image,
            "has_fallback_image": spec.id == CARD_IMAGE,
            "themes": [],
            "samples": spec.samples,
            "code_sample": CODE_SAMPLE if spec.id == CODE else None,
        }
        for spec in registry_of(app).specs
    ]
    assert all(template["samples"] for template in body["templates"])


async def test_the_guide_carries_the_example_carousel_of_the_bundle(client, app):
    body = (await client.get("/v1/guide", headers=AUTH)).json()
    bundle = registry_of(app).bundle(BUNDLE)
    example = bundle.example_carousel
    assert body["bundles"] == [
        {
            "name": BUNDLE,
            "description": bundle.description,
            "revision": bundle.revision,
            "colors": bundle.colors,
            "carousel": {
                "prompt": example.prompt,
                "slides": [
                    {"template": slide.template, "fields": slide.fields, "icon_name": None}
                    for slide in example.slides
                ],
            },
        }
    ]
    slides = body["bundles"][0]["carousel"]["slides"]
    assert [slide["template"] for slide in slides] == [COVER, CONTENT, CONTENT, CONTENT, CLOSING]


async def test_a_tenant_gets_the_guide_of_its_own_bundles_only(tenant_client, tenant_app):
    acme = (await tenant_client.get("/v1/guide", headers=tenant_auth(ACME))).json()
    builtin = tenant_app.state.tenants.builtin_ids
    assert [template["id"] for template in acme["templates"]] == sorted([*builtin, ACME_CARD])
    carousels = {bundle["name"]: bundle["carousel"] for bundle in acme["bundles"]}
    assert list(carousels) == sorted(["acme-brand", BUNDLE])
    assert carousels["acme-brand"] is None
    assert carousels[BUNDLE]["slides"][0]["template"] == COVER

    solo = (await tenant_client.get("/v1/guide", headers=tenant_auth(SOLO))).json()
    assert [template["id"] for template in solo["templates"]] == [SOLO_CARD]
    assert [(bundle["name"], bundle["carousel"]) for bundle in solo["bundles"]] == [
        ("solo-cards", None)
    ]


async def test_the_internal_key_gets_the_guide_of_the_tenant_it_names(tenant_client):
    headers = bearer(INTERNAL_KEY) | {"X-Contentgun-Tenant": SOLO}
    body = (await tenant_client.get("/v1/guide", headers=headers)).json()
    assert [template["id"] for template in body["templates"]] == [SOLO_CARD]


async def test_the_guide_names_a_video_apart_from_the_templates(video_client):
    acme, solo = tenant_auth(ACME), tenant_auth(SOLO)
    guide = (await video_client.get("/v1/guide", headers=acme)).json()
    assert guide["videos"] == [
        {
            "id": "acme-brand/talking-head",
            "bundle": "acme-brand",
            "name": "talking-head",
            "description": "A talking head.",
            "formats": ["9:16"],
            "samples": {"title": "Hallo"},
        }
    ]
    listed = (await video_client.get("/v1/templates", headers=acme)).json()
    for templates in (guide["templates"], listed["templates"]):
        assert "acme-brand/talking-head" not in [template["id"] for template in templates]
    assert (await video_client.get("/v1/guide", headers=solo)).json()["videos"] == []


async def test_a_video_has_a_picture_for_its_own_tenant_only(video_client):
    picture = await video_client.get(PICTURE, headers=tenant_auth(ACME))
    assert (picture.status_code, picture.headers["content-type"]) == (200, "image/png")
    assert picture.content == base64.b64decode(image_base64())

    foreign = await video_client.get(PICTURE, headers=tenant_auth(SOLO))
    assert foreign.status_code == 404
    assert foreign.json() == {
        "ok": False,
        "error": "No video template is called 'acme-brand/talking-head'.",
    }
    card = await video_client.get(f"/v1/guide/pictures/{ACME_CARD}", headers=tenant_auth(ACME))
    assert card.status_code == 404
    assert (await video_client.get(PICTURE)).status_code == 401
