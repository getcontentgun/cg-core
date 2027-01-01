import json
import logging

import pytest

from app import __version__
from app.config import ROOT_DIR, Settings
from app.logs import JsonFormatter
from app.main import create_app
from app.tenants_file import exported, render
from tests.conftest import SAMPLES, SITE, running, settings_for
from tests.fake_stripe import KEY, LIVE_KEY, SECRET

SMTP = {
    "mail": "smtp",
    "mail_from": "ContentGun <login@contentgun.example>",
    "smtp_host": "smtp.example",
    "smtp_user": "user",
    "smtp_password": "password",
}

STRIPE = {"stripe_secret_key": KEY, "public_app_url": SITE, "stripe_webhook_secret": SECRET}


async def test_health_names_the_version(config):
    async with running(config) as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "service": "contentgun-webapp", "version": __version__}


async def test_an_unknown_route_answers_with_the_envelope(config):
    async with running(config) as client:
        response = await client.get("/openapi.json")
    assert (response.status_code, response.json()) == (404, {"ok": False, "error": "Not found."})
    assert response.headers["X-Request-Id"]


async def test_a_start_leaves_the_file_alone(config, assets, caplog):
    caplog.set_level(logging.INFO)
    content = render(exported(SAMPLES))
    config.tenants_file.write_bytes(content)
    async with running(config):
        assert "Service ready. 0 tenants in the database." in caplog.text
    assert (config.tenants_file.read_bytes(), assets.loaded) == (content, [])


async def test_a_second_service_on_the_same_database_does_not_start(config):
    async with running(config):
        with pytest.raises(RuntimeError, match="Another service uses this database"):
            async with running(config):
                pass


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"tenants_file": ""}, "TENANTS_FILE must be set"),
        ({"tenants_file": "/missing/tenants.toml"}, "TENANTS_FILE names a folder that is missing"),
        ({"internal_key": ""}, "INTERNAL_KEY must be set"),
        ({"internal_key": "short"}, "at least 32 characters"),
        ({"assets_base_url": ""}, "ASSETS_BASE_URL must be"),
        ({"assets_base_url": "assets:8010"}, "ASSETS_BASE_URL must be"),
        ({"admin_emails": ""}, "ADMIN_EMAILS must name at least one address"),
        ({"admin_emails": "admin@contentgun.example, admin"}, "ADMIN_EMAILS names 'admin'"),
        ({"contact_email": ""}, "CONTACT_EMAIL must be the address that customers write to"),
        ({"contact_email": "the team"}, "CONTACT_EMAIL must be"),
        ({"help_video_url": "/media/setup.mp4"}, "HELP_VIDEO_URL must be an http"),
        ({"mail": "smtp"}, "SMTP_HOST must be set"),
        ({"mail": ""}, "SMTP_HOST must be set"),
        ({"smtp_host": "smtp.example"}, "MAIL=console sends no mail, but SMTP_HOST is set"),
        ({"stripe_webhook_secret": SECRET}, "STRIPE_WEBHOOK_SECRET needs a STRIPE_SECRET_KEY"),
        ({"stripe_secret_key": "pk_test_1"}, "STRIPE_SECRET_KEY must be a secret key"),
        ({"stripe_secret_key": KEY}, "PUBLIC_APP_URL must be an http"),
        (
            {"stripe_secret_key": LIVE_KEY, "public_app_url": "http://app.contentgun.example"},
            "PUBLIC_APP_URL must start with https://",
        ),
        (STRIPE | {"stripe_webhook_secret": "secret"}, "STRIPE_WEBHOOK_SECRET must be the signing"),
        (SMTP | {"smtp_password": ""}, "SMTP_USER and SMTP_PASSWORD go together"),
        (SMTP | {"mail_from": ""}, "MAIL_FROM must be a sender address"),
    ],
)
def test_the_service_names_the_setting_it_cannot_start_with(tmp_path, changes, message):
    (tmp_path / "config").mkdir()
    with pytest.raises(RuntimeError, match=message):
        create_app(settings_for(tmp_path, **changes))


def test_the_settings_of_the_server_are_enough(tmp_path):
    (tmp_path / "config").mkdir()
    create_app(settings_for(tmp_path, **SMTP))
    create_app(settings_for(tmp_path, **SMTP, **STRIPE))


@pytest.mark.parametrize(
    ("key", "is_live"),
    [("sk_test_1", False), ("rk_test_1", False), ("sk_live_1", True), (" rk_live_1 ", True)],
)
def test_the_key_says_whether_real_money_moves(key, is_live):
    settings = Settings(stripe_secret_key=key, public_app_url=f"{SITE}/")
    assert (settings.stripe_is_live, settings.stripe_secret_key) == (is_live, key.strip())
    assert settings.public_app_url == SITE


def test_a_relative_path_starts_at_the_folder_of_the_service():
    settings = Settings(tenants_file="tenants.toml", data_dir="data")
    assert (settings.tenants_file, settings.data_dir) == (
        ROOT_DIR / "tenants.toml",
        ROOT_DIR / "data",
    )


def test_the_admins_are_compared_as_an_address_is_typed():
    settings = Settings(admin_emails=" Ada@ContentGun.example,, max@contentgun.example")
    assert settings.admins == ("ada@contentgun.example", "max@contentgun.example")


def test_every_setting_is_in_the_example():
    example = (ROOT_DIR / ".env.example").read_text(encoding="utf-8")
    named = {line.lstrip("# ").partition("=")[0] for line in example.splitlines() if "=" in line}
    assert {name.upper() for name in Settings.model_fields} <= named


def test_a_log_line_has_the_fields_of_the_other_services():
    record = logging.LogRecord("app.main", logging.INFO, __file__, 1, "Ready %d", (3,), None)
    line = json.loads(JsonFormatter().format(record))
    assert set(line) == {"time", "level", "logger", "msg", "request_id"}
    assert (line["msg"], line["request_id"]) == ("Ready 3", None)
