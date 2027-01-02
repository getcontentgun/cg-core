"""What the webapp asks contentgun-assets for. The reload after a change is in tenants_file.py."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel

from app import preview_requests
from app.config import Settings
from app.errors import Refusal, as_sentence
from app.store import Tenant

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_S = 10.0
TIMEOUT_S = 15.0
# A card may wait for a place in the renderer before it is drawn.
DRAWING_TIMEOUT_S = 60.0
CATALOG_SECONDS = 30


class Bundle(BaseModel):
    """A bundle that a tenant can be given: one of its own, or one that comes with the service."""

    name: str
    builtin: bool
    colors: dict[str, str]
    templates: list[str]


class _Bundles(BaseModel):
    bundles: list[Bundle]


class CodeSample(BaseModel):
    code: str
    language: str | None
    line_numbers: bool
    highlight_lines: list[int]


class Template(BaseModel):
    """A template with what it takes, and with the samples that show it. contentgun-assets does not
    render one that videos are cut with: it only has a still, and the texts on it as samples."""

    id: str
    name: str
    description: str
    formats: list[str]
    fields: list[str]
    required: list[str]
    defaults: dict[str, str]
    icons: list[str]
    accepts_image: bool
    accepts_icon: bool
    has_fallback_image: bool
    wants_photo: bool
    is_video: bool
    themes: list[str]
    samples: dict[str, str]
    code_sample: CodeSample | None


@dataclass(frozen=True)
class TemplateBundle:
    """A bundle that a tenant sees, with its templates. The slides are the render requests of its
    example carousel, and prompt is what makes one in a chat, if the bundle has a text for that."""

    name: str
    revision: str
    colors: dict[str, str]
    templates: list[Template]
    prompt: str | None
    slides: list[dict[str, Any]]


def new_client(
    config: Settings, timeout: float = TIMEOUT_S, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    return httpx.Client(transport=transport, **_options(config, timeout))


def new_async_client(
    config: Settings, timeout: float = TIMEOUT_S, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=transport, **_options(config, timeout))


def _options(config: Settings, timeout: float) -> dict[str, Any]:
    return {
        "base_url": config.assets_base_url,
        "headers": {"Authorization": f"Bearer {config.internal_key}"},
        "timeout": httpx.Timeout(timeout, connect=CONNECT_TIMEOUT_S),
        "trust_env": False,
    }


def said(response: httpx.Response) -> str:
    """What contentgun-assets says about an error, in its own words."""
    try:
        return as_sentence(str(response.json()["error"]))
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}."


@contextmanager
def _asking(code: str) -> Iterator[None]:
    """Makes a refusal with this code of a request that gets no answer or a strange one."""
    try:
        yield
    except httpx.TimeoutException:
        raise Refusal(code, "contentgun-assets did not answer in time.") from None
    except httpx.HTTPError as exc:
        raise Refusal(code, f"contentgun-assets cannot be reached: {exc}.") from None
    except (ValueError, KeyError, TypeError):
        raise Refusal(code, "contentgun-assets gave an unknown answer.") from None


def _checked(response: httpx.Response, code: str, what: str) -> httpx.Response:
    if response.status_code != httpx.codes.OK:
        raise Refusal(code, f"contentgun-assets has no {what}. {said(response)}")
    return response


def bundles_of(tenant: str, config: Settings) -> list[Bundle]:
    """Every bundle that the tenant can be given, also those that it does not see yet."""
    with _asking("no_bundles"), new_client(config) as client:
        response = client.get(f"/v1/admin/tenants/{tenant}/bundles")
        content = _checked(response, "no_bundles", "bundles").content
        return _Bundles.model_validate_json(content).bundles


async def catalog_of(tenant: str, config: Settings) -> list[TemplateBundle]:
    """The bundles that a tenant sees, with their templates."""
    with _asking("no_templates"):
        async with new_async_client(config) as client:
            answers = await asyncio.gather(
                *(
                    client.get(path, headers=_for_tenant(tenant))
                    for path in ("/v1/templates", "/v1/guide")
                )
            )
        listed, guide = (_checked(answer, "no_templates", "templates").json() for answer in answers)
        shown = {template["id"]: template for template in guide["templates"]}
        templates = defaultdict(list)
        for template in listed["templates"]:
            both = template | shown[template["id"]]
            both["formats"] = [size["format"] for size in template["formats"]]
            templates[template["bundle"]].append(both)
        videos = defaultdict(list)
        for video in guide["videos"]:
            videos[video["bundle"]].append(_video(video))
        return [
            _bundle(bundle, templates[bundle["name"]], videos[bundle["name"]])
            for bundle in guide["bundles"]
        ]


def _video(shown: Mapping[str, Any]) -> Template:
    texts = list(shown["samples"])
    return Template(
        **shown,
        fields=texts,
        required=texts,
        defaults={},
        icons=[],
        accepts_image=False,
        accepts_icon=False,
        has_fallback_image=False,
        wants_photo=False,
        is_video=True,
        themes=[],
        code_sample=None,
    )


def _bundle(
    shown: Mapping[str, Any], templates: list[dict[str, Any]], videos: list[Template]
) -> TemplateBundle:
    example, colors = shown["carousel"], shown["colors"]
    cards = [
        Template(**template, wants_photo=preview_requests.wants_photo(template), is_video=False)
        for template in templates
    ]
    return TemplateBundle(
        name=shown["name"],
        revision=shown["revision"],
        colors=colors,
        templates=cards + videos,
        prompt=None if example is None else example["prompt"],
        slides=preview_requests.slides(example, templates, colors),
    )


async def draw(tenant: str, body: Mapping[str, Any], config: Settings) -> bytes:
    """A card as a PNG, that shows a template and that nobody has asked for."""
    with _asking("no_preview"):
        async with new_async_client(config, DRAWING_TIMEOUT_S) as client:
            headers = _for_tenant(tenant) | {"X-Contentgun-Preview": "1"}
            response = await client.post("/v1/render", json=body, headers=headers)
        return _checked(response, "no_preview", "picture").content


async def still_of(tenant: str, video: str, config: Settings) -> tuple[bytes, str]:
    """The picture of a template that videos are cut with, and its media type."""
    with _asking("no_preview"):
        async with new_async_client(config) as client:
            path = f"/v1/guide/pictures/{video}"
            response = await client.get(path, headers=_for_tenant(tenant))
        picture = _checked(response, "no_preview", "picture")
        return picture.content, picture.headers["Content-Type"]


def _for_tenant(tenant: str) -> dict[str, str]:
    return {"X-Contentgun-Tenant": tenant}


@dataclass(frozen=True)
class _Kept:
    bundles: list[str]
    until: float
    asked: asyncio.Task[list[TemplateBundle]]

    @property
    def failed(self) -> bool:
        return self.asked.done() and (self.asked.cancelled() or self.asked.exception() is not None)


class Catalogs:
    """What catalog_of() says about each tenant. Kept for a moment, because every picture on a page
    asks for it as well."""

    def __init__(self, config: Settings, clock: Callable[[], float]):
        self._config = config
        self._clock = clock
        self._kept: dict[str, _Kept] = {}

    async def of(self, tenant: Tenant) -> list[TemplateBundle]:
        bundles = [brand.bundle for brand in tenant.brands]
        now = self._clock()
        kept = self._kept.get(tenant.name)
        if kept is None or kept.bundles != bundles or kept.until <= now or kept.failed:
            asked = asyncio.create_task(catalog_of(tenant.name, self._config))
            asked.add_done_callback(lambda done: _note(tenant.name, done))
            kept = self._kept[tenant.name] = _Kept(bundles, now + CATALOG_SECONDS, asked)
        # Whoever goes away does not take the answer from the others who wait for it.
        return await asyncio.shield(kept.asked)


def _note(tenant: str, asked: asyncio.Task[list[TemplateBundle]]) -> None:
    """Whoever waits for the templates only hears that there are none."""
    error = None if asked.cancelled() else asked.exception()
    if isinstance(error, Refusal):
        logger.warning("No templates tenant=%s: %s", tenant, error)
