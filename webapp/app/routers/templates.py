"""The templates of a tenant with their pictures, for its users, and for the admin who has opened
it. The routes are coroutines, because they wait for contentgun-assets: a page with twenty pictures
would else take up twenty threads until the last one is drawn."""

from collections.abc import Mapping
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app import preview_requests
from app.access import Admin, Member, OpenStore, never_stored
from app.assets import Catalogs, Template, TemplateBundle, still_of
from app.errors import ApiError
from app.store import Tenant

router = APIRouter(prefix="/api", dependencies=[Depends(never_stored)])

# For a picture whose address has the revision of its bundle in it.
KEPT = "private, max-age=31536000, immutable"


class Carousel(BaseModel):
    """The example carousel of a brand: the prompt that makes it, and the headline of each slide."""

    prompt: str | None
    format: str
    slides: list[str]


class BrandView(BaseModel):
    """A bundle as the user interface shows it to a customer, who knows it as a brand."""

    name: str
    title: str
    revision: str
    colors: dict[str, str]
    templates: list[Template]
    carousel: Carousel | None


def _own(member: Member, store: OpenStore) -> Tenant:
    return store.tenant(member.tenant)


def _opened(name: str, admin: Admin, store: OpenStore) -> Tenant:
    return store.tenant(name)


async def _catalogs(request: Request) -> Catalogs:
    return request.app.state.catalogs


Own = Annotated[Tenant, Depends(_own)]
Opened = Annotated[Tenant, Depends(_opened)]
KnownCatalogs = Annotated[Catalogs, Depends(_catalogs)]


async def _brands(tenant: Tenant, catalogs: Catalogs) -> list[BrandView]:
    """In the order in which the tenant was given them."""
    titles = {brand.bundle: brand.title for brand in tenant.brands}
    places = {bundle: place for place, bundle in enumerate(titles)}
    bundles = sorted(
        await catalogs.of(tenant), key=lambda bundle: places.get(bundle.name, len(places))
    )
    return [_view(bundle, titles.get(bundle.name, "")) for bundle in bundles]


def _view(bundle: TemplateBundle, title: str) -> BrandView:
    carousel = None
    if bundle.slides:
        carousel = Carousel(
            prompt=bundle.prompt,
            format=bundle.slides[0]["format"],
            slides=[slide.get("headline", "") for slide in bundle.slides],
        )
    return BrandView(
        name=bundle.name,
        title=title,
        revision=bundle.revision,
        colors=bundle.colors,
        templates=bundle.templates,
        carousel=carousel,
    )


class _Pictures:
    """The pictures of a bundle, for the routes that show one."""

    def __init__(self, bundle: str, request: Request, catalogs: KnownCatalogs, revision: str = ""):
        self._name = bundle
        self._revision = revision
        self._catalogs = catalogs
        self._previews = request.app.state.previews
        self._settings = request.app.state.settings

    async def card(self, tenant: Tenant, template: str, size: str) -> Response:
        bundle = await self._bundle(tenant)
        for known in bundle.templates:
            for fmt in known.formats:
                if (known.name, fmt.replace(":", "x")) == (template, size):
                    if known.is_video:
                        still, media_type = await still_of(tenant.name, known.id, self._settings)
                        return self._answer(bundle, still, media_type)
                    body = preview_requests.card(known.model_dump(), fmt, bundle.colors)
                    return await self._picture(tenant, bundle, f"{template}_{size}", body)
        raise ApiError(404, "Not found.")

    async def slide(self, tenant: Tenant, number: int) -> Response:
        bundle = await self._bundle(tenant)
        if not 1 <= number <= len(bundle.slides):
            raise ApiError(404, "Not found.")
        # No name of a template starts like this one.
        return await self._picture(tenant, bundle, f"_slide_{number}", bundle.slides[number - 1])

    async def _bundle(self, tenant: Tenant) -> TemplateBundle:
        for bundle in await self._catalogs.of(tenant):
            if bundle.name == self._name:
                return bundle
        raise ApiError(404, "Not found.")

    async def _picture(
        self, tenant: Tenant, bundle: TemplateBundle, name: str, body: Mapping[str, Any]
    ) -> Response:
        picture = await self._previews.show(tenant.name, bundle, name, body)
        return self._answer(bundle, picture, "image/png")

    def _answer(self, bundle: TemplateBundle, picture: bytes, media_type: str) -> Response:
        kept = KEPT if self._revision == bundle.revision else "no-store"
        return Response(picture, media_type=media_type, headers={"Cache-Control": kept})


Pictures = Annotated[_Pictures, Depends()]


@router.get("/templates")
async def list_templates(tenant: Own, catalogs: KnownCatalogs) -> list[BrandView]:
    return await _brands(tenant, catalogs)


@router.get("/previews/{bundle}/{template}/{size}", include_in_schema=False)
async def show_card(template: str, size: str, tenant: Own, pictures: Pictures) -> Response:
    return await pictures.card(tenant, template, size)


@router.get("/slides/{bundle}/{number}", include_in_schema=False)
async def show_slide(number: int, tenant: Own, pictures: Pictures) -> Response:
    return await pictures.slide(tenant, number)


@router.get("/tenants/{name}/templates")
async def list_templates_of(tenant: Opened, catalogs: KnownCatalogs) -> list[BrandView]:
    return await _brands(tenant, catalogs)


@router.get("/tenants/{name}/previews/{bundle}/{template}/{size}", include_in_schema=False)
async def show_card_of(template: str, size: str, tenant: Opened, pictures: Pictures) -> Response:
    return await pictures.card(tenant, template, size)


@router.get("/tenants/{name}/slides/{bundle}/{number}", include_in_schema=False)
async def show_slide_of(number: int, tenant: Opened, pictures: Pictures) -> Response:
    return await pictures.slide(tenant, number)
