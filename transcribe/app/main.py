import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI

from app import __version__, audio, gemini
from app.config import Settings, settings
from app.errors import register_exception_handlers
from app.jobs import Limits, Runner, Transcriber
from app.logs import configure_logging
from app.request_id import RequestIdMiddleware
from app.routers import health, transcriptions
from app.store import Store
from app.tenants import Tenants
from app.tokens import Signer

logger = logging.getLogger(__name__)

SWEEP_INTERVAL_S = 600.0


async def _sweep_regularly(store: Store, runner: Runner) -> None:
    while True:
        await asyncio.sleep(SWEEP_INTERVAL_S)
        try:
            store.sweep(runner.active)
        except Exception:
            logger.exception("The sweep of the job folders failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config: Settings = app.state.settings
    app.state.ffmpeg = await audio.ffmpeg_version()
    client = None
    transcriber: Transcriber | None = app.state.transcriber
    if transcriber is None:
        client = gemini.new_client(config.gemini_timeout_s)
        transcriber = gemini.Gemini(
            client,
            api_key=config.gemini_api_key,
            model=config.gemini_model,
            timeout_s=config.gemini_timeout_s,
        )
    store: Store = app.state.store
    runner = Runner(
        store,
        transcriber,
        Limits(
            max_audio_seconds=config.max_audio_seconds,
            chunk_seconds=config.chunk_seconds,
            gemini_concurrency=config.gemini_concurrency,
            max_jobs=config.max_jobs,
        ),
    )
    app.state.runner = runner
    removed = store.sweep(set(), startup=True)
    sweeper = asyncio.create_task(_sweep_regularly(store, runner))
    logger.info(
        "Service ready. ffmpeg %s, model %s, parts of %d seconds, %d removed at start.",
        app.state.ffmpeg,
        config.gemini_model,
        config.chunk_seconds,
        removed,
    )
    try:
        yield
    finally:
        sweeper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sweeper
        await runner.close()
        if client is not None:
            await client.aclose()


def _check(config: Settings, transcriber: Transcriber | None) -> None:
    if transcriber is None and not config.gemini_api_key.strip():
        raise RuntimeError("GEMINI_API_KEY is not set.")
    url = config.public_files_url.strip()
    if url:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.query:
            raise RuntimeError(
                "PUBLIC_FILES_URL must be an https:// address such as https://files.contentgun.de."
            )
    if config.internal_key.strip() and not url:
        raise RuntimeError("INTERNAL_KEY needs PUBLIC_FILES_URL, the base of the signed URLs.")


def create_app(
    config: Settings | None = None,
    *,
    tenants: Tenants | None = None,
    transcriber: Transcriber | None = None,
) -> FastAPI:
    """The service. Without tenants they come from the settings; without a transcriber the
    lifespan builds the client of Gemini."""
    config = config or settings
    configure_logging(config.log_format)
    _check(config, transcriber)
    if tenants is None:
        tenants = Tenants(
            tenants_file=config.tenants_file,
            api_keys=config.api_key_list,
            internal_key=config.internal_key,
        )

    app = FastAPI(
        title="contentgun-transcribe",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = config
    app.state.tenants = tenants
    app.state.transcriber = transcriber
    app.state.store = Store(config.data_dir, config.transcript_ttl_hours)
    app.state.signer = Signer(config.internal_key.strip()) if config.internal_key.strip() else None
    app.state.ffmpeg = None

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(transcriptions.router)
    return app
