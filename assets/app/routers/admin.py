from fastapi import APIRouter, Depends, Request

from app.auth import internal_access
from app.errors import ApiError
from app.schemas import (
    ReloadResponse,
    TenantBundleInfo,
    TenantBundlesResponse,
    TenantSummary,
)
from app.tenants import TenantDirectory

router = APIRouter(prefix="/v1/admin", tags=["admin"], dependencies=[Depends(internal_access)])


@router.post("/reload", response_model=ReloadResponse)
async def reload(request: Request) -> ReloadResponse:
    directory = await request.app.state.reloader.reload(request.app)
    return ReloadResponse(
        tenants=[
            TenantSummary(name=tenant.name, templates=len(tenant.registry.ids))
            for tenant in directory.tenants
        ]
    )


@router.get("/tenants/{name}/bundles", response_model=TenantBundlesResponse)
async def tenant_bundles(name: str, request: Request) -> TenantBundlesResponse:
    """What the bundle list of a tenant can name: every bundle of its own, and the built-in ones."""
    directory: TenantDirectory = request.app.state.tenants
    tenant = directory.find(name)
    if tenant is None:
        raise ApiError(404, f"No tenant is called {name!r}.")
    return TenantBundlesResponse(
        bundles=[
            TenantBundleInfo(
                name=bundle.name,
                builtin=builtin,
                colors=dict(bundle.colors),
                templates=sorted(spec.id for spec in bundle.specs.values()),
            )
            for bundles, builtin in ((tenant.bundles, False), (directory.builtin_bundles, True))
            for bundle in bundles
        ]
    )
