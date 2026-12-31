import os

INTERNAL_KEY = "internal-key-of-the-test-suite-0123456789"

# Assigned, not setdefault: an exported variable in the developer's shell or a line in .env
# must not silently change what the suite is testing. A blank value counts as unset.
os.environ["INTERNAL_KEY"] = INTERNAL_KEY
os.environ["ASSETS_BASE_URL"] = "http://assets.example"
os.environ["ADMIN_EMAILS"] = "admin@contentgun.example"
os.environ["MAIL"] = "console"
os.environ["LOG_FORMAT"] = "text"
for name in (
    "TENANTS_FILE",
    "DATA_DIR",
    "MAIL_FROM",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SECURITY",
    "SMTP_USER",
    "SMTP_PASSWORD",
):
    os.environ[name] = ""

import hashlib  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app import tenants_file  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.store import (  # noqa: E402
    MONTH,
    OWNER,
    BillingAddress,
    Brand,
    Store,
    Subscription,
    Tenant,
    User,
    open_store,
)

NOW = 1_798_100_000
REFUSAL = "Nothing was reloaded, the tenants and bundles in use stay active. No bundle 'acme'."


def key_hash(key: str) -> str:
    return f"sha256:{hashlib.sha256(key.encode('utf-8')).hexdigest()}"


def tenant_of(name: str, **changes: Any) -> Tenant:
    """A tenant as an import leaves it: one user, one key and one bundle, named after it."""
    values: dict[str, Any] = {
        "company": "",
        "transcribe": False,
        "publish": False,
        "api": True,
        "default_template": f"{name}/card",
        "locked_at": None,
        "created_at": NOW,
        "brands": (Brand(name),),
        "users": (User(f"team@{name}.example", "", OWNER, NOW),),
        "api_keys": (key_hash(f"{name}-key"),),
    }
    return Tenant(name=name, **(values | changes))


ACME = tenant_of(
    "acme",
    company="Acme GmbH",
    transcribe=True,
    publish=True,
    brands=(Brand("acme"), Brand("acme-events", "Events")),
    users=(
        User("team@acme.example", "Ada Acme", OWNER, NOW),
        User("max@acme.example", "", OWNER, NOW),
    ),
    domains=("acme.example", "events.acme.example"),
    subscription=Subscription("corporate", MONTH, 9900, "2027-01-01", 2, None),
    billing=BillingAddress(
        "Acme GmbH", "", "Main Street 1", "12345", "Town", "", "", "ap@acme.example", NOW, "console"
    ),
)
STUDIO = tenant_of("studio", api=False, publish=True, brands=(), default_template=None)
SOLO = tenant_of("solo", transcribe=True, domains=("solo.example",), locked_at=NOW)
SAMPLES = (ACME, STUDIO, SOLO)


def settings_for(tmp_path: Path, **changes: Any) -> Settings:
    values: dict[str, Any] = {
        "tenants_file": tmp_path / "config" / "tenants.toml",
        "data_dir": tmp_path / "data",
    }
    return Settings(**(values | changes))


class FakeAssets:
    """The contentgun-assets behind the tenants file. It answers a reload with 200, or with what is
    next in answers, a status or an error, and keeps what the file said each time."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self.answers: list[int | BaseException] = []
        self.loaded: list[bytes | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) == ("POST", "/v1/admin/reload")
        assert request.headers["Authorization"] == f"Bearer {INTERNAL_KEY}"
        self.loaded.append(self._path.read_bytes() if self._path.exists() else None)
        answer = self.answers.pop(0) if self.answers else 200
        if isinstance(answer, BaseException):
            raise answer
        body = {"ok": True, "tenants": []} if answer == 200 else {"ok": False, "error": REFUSAL}
        return httpx.Response(answer, json=body)


@asynccontextmanager
async def running(config: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(config)
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(self, request):
        raise AssertionError(f"The test asked the network for {request.url.host}.")

    async def refuse_async(self, request):
        refuse(self, request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", refuse_async)


@pytest.fixture
def config(tmp_path):
    (tmp_path / "config").mkdir()
    return settings_for(tmp_path)


@pytest.fixture
def store(config):
    opened = open_store(config)
    yield opened
    opened.close()


@pytest.fixture
def assets(config, monkeypatch):
    service = FakeAssets(config.tenants_file)
    new_client = tenants_file.new_client
    monkeypatch.setattr(
        tenants_file,
        "new_client",
        lambda config: new_client(config, httpx.MockTransport(service)),
    )
    return service


def fill(store: Store, config: Settings, *tenants: Tenant) -> bytes:
    """Puts tenants into the database, and into the file what it says about them."""
    for tenant in tenants:
        store.add_tenant(tenant)
    content = tenants_file.render(tenants_file.exported(tenants))
    config.tenants_file.write_bytes(content)
    return content
