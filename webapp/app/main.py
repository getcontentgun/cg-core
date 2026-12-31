import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app import __version__
from app.config import Settings, check, settings
from app.errors import register_exception_handlers
from app.frontend import DIST_DIR, add_frontend
from app.login import Logins
from app.logs import configure_logging
from app.mailer import Mailer
from app.request_id import RequestIdMiddleware
from app.routers import health, login, plans, tenants
from app.store import open_store

logger = logging.getLogger(__name__)

ROUTERS = (health.router, login.router, plans.router, tenants.router)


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


def create_app(
    config: Settings | None = None,
    clock: Callable[[], float] = time.time,
    frontend: Path = DIST_DIR,
) -> FastAPI:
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
    app.state.clock = clock
    app.state.logins = Logins(clock)
    app.state.mailer = Mailer(config)

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    for router in ROUTERS:
        app.include_router(router)
    add_frontend(app, frontend)
    return app
