from fastapi import APIRouter

from app import __version__

router = APIRouter()


@router.get("/health", include_in_schema=False)
async def health() -> dict:
    return {"ok": True, "service": "contentgun-webapp", "version": __version__}
