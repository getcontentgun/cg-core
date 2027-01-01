import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app import __version__
from app.assets import Catalogs
from app.config import Settings, check, settings
from app.errors import register_exception_handlers
from app.frontend import DIST_DIR, add_frontend
from app.login import Logins
from app.logs import configure_logging
from app.mailer import Mailer
from app.previews import Previews, forget_others
from app.request_id import RequestIdMiddleware
from app.routers import account, health, login, payments, plans, templates, tenants
from app.store import open_store

logger = logging.getLogger(__name__)

ROUTERS = (
    health.router,
    login.router,
    account.router,
    templates.router,
    plans.router,
    tenants.router,
    payments.router,
    payments.messages,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = app.state.settings
    store = open_store(config)
    try:
        store.hold()
        app.state.store = store
        # ADMIN_EMAILS may name others than before, and a tenant may have gone without its pictures.
        store.end_sessions_of_strangers(config.admins)
        names = [tenant.name for tenant in store.tenants()]
        forget_others(names, config)
        logger.info("Service ready. %d tenants in the database.", len(names))
        yield
        await app.state.previews.close()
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
    app.state.catalogs = Catalogs(config, clock)
    app.state.previews = Previews(config)

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    for router in ROUTERS:
        app.include_router(router)
    add_frontend(app, frontend, config.help_video_url)
    return app
