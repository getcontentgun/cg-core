from fastapi import APIRouter, Request

from app import __version__

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict:
    return {
        "ok": True,
        "service": "contentgun-transcribe",
        "version": __version__,
        "ffmpeg": request.app.state.ffmpeg,
    }
