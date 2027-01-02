from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.auth import CurrentTenant
from app.code import CodeSample
from app.errors import ApiError
from app.guides import ExampleCarousel
from app.schemas import (
    CodeSampleInfo,
    ExampleCarouselInfo,
    ExampleSlideInfo,
    GuideBundleInfo,
    GuideResponse,
    GuideTemplateInfo,
    GuideVideoInfo,
)

router = APIRouter(prefix="/v1", tags=["guide"])


def _carousel(example: ExampleCarousel | None) -> ExampleCarouselInfo | None:
    if example is None:
        return None
    slides = [
        ExampleSlideInfo(
            template=slide.template, fields=dict(slide.fields), icon_name=slide.icon_name
        )
        for slide in example.slides
    ]
    return ExampleCarouselInfo(prompt=example.prompt, slides=slides)


def _code_sample(sample: CodeSample | None) -> CodeSampleInfo | None:
    if sample is None:
        return None
    return CodeSampleInfo(
        code=sample.code,
        language=sample.language,
        line_numbers=sample.line_numbers,
        highlight_lines=list(sample.highlight_lines),
    )


@router.get("/guide", response_model=GuideResponse)
async def guide(tenant: CurrentTenant) -> GuideResponse:
    registry = tenant.registry
    bundles = [
        GuideBundleInfo(
            name=bundle.name,
            description=bundle.description,
            revision=bundle.revision,
            colors=dict(bundle.colors),
            carousel=_carousel(bundle.example_carousel),
        )
        for bundle in registry.bundles
    ]
    templates = [
        GuideTemplateInfo(
            id=spec.id,
            bundle=spec.bundle,
            description=spec.description,
            accepts_image=spec.accepts_image,
            has_fallback_image=spec.fallback_image is not None,
            themes=list(spec.themes),
            samples=dict(spec.samples),
            code_sample=_code_sample(spec.code_sample),
        )
        for spec in registry.specs
    ]
    videos = [
        GuideVideoInfo(
            id=video.id,
            bundle=video.bundle,
            name=video.name,
            description=video.description,
            formats=list(video.formats),
            samples=dict(video.samples),
        )
        for video in registry.videos
    ]
    return GuideResponse(bundles=bundles, templates=templates, videos=videos)


@router.get("/guide/pictures/{bundle}/{name}", response_class=FileResponse)
async def video_picture(bundle: str, name: str, tenant: CurrentTenant) -> FileResponse:
    """The still of a video template."""
    wanted = f"{bundle}/{name}"
    for video in tenant.registry.videos:
        if video.id == wanted:
            return FileResponse(video.picture, media_type=video.picture_type)
    raise ApiError(404, f"No video template is called {wanted!r}.")
