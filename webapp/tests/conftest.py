import os

INTERNAL_KEY = "internal-key-of-the-test-suite-0123456789"

# Assigned, not setdefault: an exported variable in the developer's shell or a line in .env
# must not silently change what the suite is testing. A blank value counts as unset.
os.environ["INTERNAL_KEY"] = INTERNAL_KEY
os.environ["ASSETS_BASE_URL"] = "http://assets.example"
os.environ["ADMIN_EMAILS"] = "admin@contentgun.example"
os.environ["CONTACT_EMAIL"] = "hello@contentgun.example"
os.environ["MAIL"] = "console"
os.environ["LOG_FORMAT"] = "text"
for name in (
    "TENANTS_FILE",
    "DATA_DIR",
    "HELP_VIDEO_URL",
    "PUBLIC_APP_URL",
    "STRIPE_SECRET_KEY",
    "STRIPE_WEBHOOK_SECRET",
    "MAIL_FROM",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SECURITY",
    "SMTP_USER",
    "SMTP_PASSWORD",
):
    os.environ[name] = ""

import asyncio  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
from collections.abc import AsyncIterator  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from email.message import EmailMessage  # noqa: E402
from html import unescape  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app import assets as assets_module  # noqa: E402
from app import stripe as stripe_module  # noqa: E402
from app import tenants_file  # noqa: E402
from app.config import Settings  # noqa: E402
from app.login import Login  # noqa: E402
from app.mailer import Mailer  # noqa: E402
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
from tests import fake_stripe  # noqa: E402

NOW = 1_798_100_000
SITE = "https://app.contentgun.example"
ADMIN = "admin@contentgun.example"
USER = "team@acme.example"
CONTACT = "hello@contentgun.example"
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
        "Acme GmbH",
        "",
        "Main Street 1",
        "12345",
        "Town",
        "DE",
        "",
        "ap@acme.example",
        NOW,
        "console",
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


def text_of(message: EmailMessage) -> str:
    return message.get_body(("plain",)).get_content()


def html_of(message: EmailMessage) -> str:
    return message.get_body(("html",)).get_content()


def visible(message: EmailMessage) -> str:
    """What the HTML of a mail says, without its tags and on one line."""
    html = html_of(message)
    body = re.sub(r"<!--.*?-->|<[^>]+>", " ", html[html.index("<body") :], flags=re.S)
    return " ".join(unescape(body).split())


def template_of(template_id: str, **changes: Any) -> dict[str, Any]:
    """A template with all that contentgun-assets says about it, in its two answers."""
    bundle, _, name = template_id.partition("/")
    values = {
        "id": template_id,
        "bundle": bundle,
        "name": name,
        "description": f"What {name} is for.",
        "formats": ["4:5"],
        "fields": ["headline", "handle"],
        "required": ["headline"],
        "defaults": {"handle": ""},
        "icons": [],
        "accepts_image": False,
        "accepts_icon": False,
        "has_fallback_image": False,
        "themes": [],
        "samples": {"headline": f"A {name}", "handle": "@acme"},
        "code_sample": None,
    }
    return values | changes


VIDEO = {
    "id": "acme/talking-head",
    "bundle": "acme",
    "name": "talking-head",
    "description": "What talking-head is for.",
    "formats": ["9:16"],
    "samples": {"title": "A title"},
}
CAROUSEL_NAMES = ("carousel-cover", "carousel-content", "carousel-closing")
EXAMPLE = {
    "prompt": "Erstelle mit ContentGun ein Karussell.",
    "slides": [
        {"template": f"acme/{name}", "fields": {"headline": f"Slide {number}"}, "icon_name": icon}
        for number, (name, icon) in enumerate(
            zip(CAROUSEL_NAMES, (None, "rocket", None), strict=True), start=1
        )
    ],
}


class FakeAssets:
    """The contentgun-assets behind the webapp. It answers with 200, or with what is next in
    answers, a status or an error, and keeps what the tenants file said at each reload and every
    card it was to draw. Its bundles are the same for every tenant."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self.answers: list[int | BaseException] = []
        self.loaded: list[bytes | None] = []
        self.asked: list[str] = []
        self.bundles = [
            {
                "name": "acme",
                "builtin": False,
                "colors": {"color-accent": "#f2b33d"},
                "templates": ["acme/card", "acme/quote"],
            },
            {"name": "demo", "builtin": True, "colors": {}, "templates": ["demo/card"]},
        ]
        self.templates = [
            template_of("acme-events/card"),
            template_of("acme/card", formats=["4:5", "1:1"]),
            template_of("acme/card-image", accepts_image=True),
            *(
                template_of(
                    f"acme/{name}",
                    formats=["4:5", "1:1"],
                    fields=["headline", "pagination", "handle"],
                )
                for name in CAROUSEL_NAMES
            ),
        ]
        self.guide = [
            {"name": "acme", "revision": "a1", "colors": {}, "carousel": EXAMPLE},
            {"name": "acme-events", "revision": "e1", "colors": {}, "carousel": None},
        ]
        self.videos: list[dict[str, Any]] = []
        self.drawn: list[tuple[str, dict[str, Any]]] = []
        self.may_draw = asyncio.Event()
        self.may_draw.set()
        self.drawing = 0

    def __call__(self, request: httpx.Request) -> Any:
        assert request.headers["Authorization"] == f"Bearer {INTERNAL_KEY}"
        path = request.url.path
        if path == "/v1/render":
            return self._draw(request)
        if (request.method, path) == ("POST", "/v1/admin/reload"):
            self.loaded.append(self._path.read_bytes() if self._path.exists() else None)
            return self._answer({"ok": True, "tenants": []})
        assert request.method == "GET"
        tenant = request.headers.get("X-Contentgun-Tenant")
        self.asked.append(path if tenant is None else f"{path} {tenant}")
        if path == "/v1/templates":
            listed = [
                template | {"formats": [{"format": size} for size in template["formats"]]}
                for template in self.templates
            ]
            return self._answer({"ok": True, "bundles": [], "templates": listed})
        if path == "/v1/guide":
            shown = {"bundles": self.guide, "templates": self.templates, "videos": self.videos}
            return self._answer({"ok": True} | shown)
        if path == f"/v1/guide/pictures/{VIDEO['id']}":
            still = self._answer(b"still")
            still.headers["Content-Type"] = "image/jpeg"
            return still
        return self._answer({"ok": True, "bundles": self.bundles})

    def _answer(self, body: Any) -> httpx.Response:
        answer = self.answers.pop(0) if self.answers else 200
        if isinstance(answer, BaseException):
            raise answer
        if answer != 200:
            return httpx.Response(answer, json={"error": REFUSAL})
        if isinstance(body, bytes):
            return httpx.Response(200, content=body)
        return httpx.Response(200, json=body)

    async def _draw(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Contentgun-Preview"]
        self.drawing += 1
        assert self.drawing == 1, "two pictures at once"
        self.drawn.append((request.headers["X-Contentgun-Tenant"], json.loads(request.content)))
        await self.may_draw.wait()
        self.drawing -= 1
        return self._answer(f"picture {len(self.drawn)}".encode())


class Clock:
    def __init__(self, now: float = NOW):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@asynccontextmanager
async def running(config: Settings, **options: Any) -> AsyncIterator[httpx.AsyncClient]:
    """The service as a browser reaches it. Without a frontend, unless the test brings one."""
    app = create_app(config, **({"frontend": Path("missing")} | options))
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(
            transport=transport, base_url=SITE, headers={"Origin": SITE}
        ) as client:
            yield client


@asynccontextmanager
async def signed_in(
    config: Settings, outbox: list[Login], email: str = ADMIN, **options: Any
) -> AsyncIterator[httpx.AsyncClient]:
    async with running(config, **({"clock": Clock()} | options)) as client:
        await sign_in(client, outbox, email)
        yield client


async def sign_in(client: httpx.AsyncClient, outbox: list[Login], email: str = ADMIN) -> None:
    started = await client.post("/api/login", json={"email": email})
    body = {"id": started.json()["id"], "code": outbox[-1].code}
    response = await client.post("/api/login/code", json=body)
    assert response.status_code == 200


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

    def answering(make):
        return lambda *arguments: make(*arguments, transport=httpx.MockTransport(service))

    for name in ("new_client", "new_async_client"):
        monkeypatch.setattr(assets_module, name, answering(getattr(assets_module, name)))
    return service


@pytest.fixture
def stripe(config, monkeypatch):
    """A Stripe that answers, and the settings that turn the payments on."""
    service, make = fake_stripe.FakeStripe(NOW), stripe_module.new_client
    monkeypatch.setattr(
        stripe_module, "new_client", lambda config: make(config, httpx.MockTransport(service))
    )
    config.public_app_url = SITE
    config.stripe_secret_key = fake_stripe.KEY
    config.stripe_webhook_secret = fake_stripe.SECRET
    return service


@pytest.fixture
def outbox(monkeypatch):
    """The sign-ins whose code went out by mail."""
    sent: list[Login] = []
    monkeypatch.setattr(Mailer, "send_code", lambda self, login: sent.append(login))
    return sent


@pytest.fixture
def filled(store, config, assets):
    """The samples in the database and in the file, with a contentgun-assets that answers."""
    fill(store, config, *SAMPLES)
    return store


def fill(store: Store, config: Settings, *tenants: Tenant) -> bytes:
    """Puts tenants into the database, and into the file what it says about them."""
    for tenant in tenants:
        store.add_tenant(tenant)
    content = tenants_file.render(tenants_file.exported(tenants))
    config.tenants_file.write_bytes(content)
    return content
