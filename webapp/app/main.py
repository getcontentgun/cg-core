import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.config import Settings, check, settings
from app.errors import register_exception_handlers
from app.logs import configure_logging
from app.request_id import RequestIdMiddleware
from app.routers import health
from app.store import open_store

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = open_store(app.state.settings)
    try:
        store.hold()
        app.state.store = store
        logger.info("Service ready. %d tenants in the database.", len(store.tenants()))
        yield
    finally:
        store.close()


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or settings
    configure_logging(config.log_format)
    check(config)

    app = FastAPI(
        title="contentgun-webapp",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = config

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    return app
