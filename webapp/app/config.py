import re
from email.utils import parseaddr
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.rules import is_address, normalize

ROOT_DIR = Path(__file__).resolve().parents[1]
MIN_INTERNAL_KEY_LENGTH = 32
# A secret key or a restricted one. The publishable pk_ cannot do what the webapp needs.
STRIPE_KEY = re.compile(r"(sk|rk)_(test|live)_\S+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    tenants_file: Path | None = None
    assets_base_url: str = ""
    internal_key: str = ""
    data_dir: Path = ROOT_DIR / "data"
    admin_emails: str = ""
    contact_email: str = ""
    help_video_url: str = ""
    public_app_url: str = ""
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    mail: Literal["smtp", "console"] = "smtp"
    mail_from: str = ""
    smtp_host: str = ""
    smtp_port: int | None = Field(default=None, gt=0, lt=65536)
    smtp_security: Literal["starttls", "tls"] = "starttls"
    smtp_user: str = ""
    smtp_password: str = ""
    log_format: Literal["text", "json"] = "text"

    @field_validator("*", mode="before")
    @classmethod
    def blank_means_default(cls, value: object, info: ValidationInfo) -> object:
        # Compose and the test suite blank a variable this way; env_ignore_empty would fall back to
        # the line in .env instead.
        if isinstance(value, str) and not value.strip():
            return cls.model_fields[info.field_name].default
        return value

    @field_validator("mail", "smtp_security", "log_format", mode="before")
    @classmethod
    def ignore_case(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("assets_base_url", "public_app_url")
    @classmethod
    def without_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @field_validator(
        "internal_key",
        "contact_email",
        "help_video_url",
        "stripe_secret_key",
        "stripe_webhook_secret",
    )
    @classmethod
    def without_spaces(cls, value: str) -> str:
        return value.strip()

    @field_validator("tenants_file", "data_dir")
    @classmethod
    def anchor_path(cls, value: Path | None) -> Path | None:
        if value is None:
            return None
        value = value.expanduser()
        return value if value.is_absolute() else ROOT_DIR / value

    @property
    def admins(self) -> tuple[str, ...]:
        """The addresses that manage every tenant."""
        listed = (normalize(address) for address in self.admin_emails.split(","))
        return tuple(dict.fromkeys(address for address in listed if address))

    @property
    def stripe_is_live(self) -> bool:
        """Whether the key moves real money, and not that of a sandbox."""
        return "_live_" in self.stripe_secret_key


def _check_address(name: str, value: str, example: str) -> None:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.query or parts.fragment:
        raise RuntimeError(f"{name} must be an http:// or https:// address such as {example}.")


def _check_mail(config: Settings) -> None:
    if config.mail == "console":
        if config.smtp_host.strip():
            raise RuntimeError(
                "MAIL=console sends no mail, but SMTP_HOST is set. Leave SMTP_HOST empty or set "
                "MAIL=smtp."
            )
        return
    if not config.smtp_host.strip():
        raise RuntimeError(
            "SMTP_HOST must be set: the codes of the login go out by mail. For development, "
            "MAIL=console writes them to the log instead."
        )
    if bool(config.smtp_user) != bool(config.smtp_password):
        raise RuntimeError("SMTP_USER and SMTP_PASSWORD go together: set both or neither.")
    if "@" not in parseaddr(config.mail_from)[1] or not config.mail_from.isprintable():
        raise RuntimeError(
            "MAIL_FROM must be a sender address, such as 'ContentGun <login@contentgun.de>'."
        )


def _check_stripe(config: Settings) -> None:
    if not config.stripe_secret_key:
        if config.stripe_webhook_secret:
            raise RuntimeError("STRIPE_WEBHOOK_SECRET needs a STRIPE_SECRET_KEY next to it.")
        return
    if not STRIPE_KEY.fullmatch(config.stripe_secret_key):
        raise RuntimeError(
            "STRIPE_SECRET_KEY must be a secret key of Stripe, which starts with sk_, or a "
            "restricted one, which starts with rk_."
        )
    if config.stripe_webhook_secret and not config.stripe_webhook_secret.startswith("whsec_"):
        raise RuntimeError(
            "STRIPE_WEBHOOK_SECRET must be the signing secret of the endpoint, which starts with "
            "whsec_."
        )
    _check_address("PUBLIC_APP_URL", config.public_app_url, "https://app.contentgun.example")
    if config.stripe_is_live and not config.public_app_url.startswith("https://"):
        raise RuntimeError("PUBLIC_APP_URL must start with https:// with a live key of Stripe.")


def check(config: Settings) -> None:
    """What the service and its admin commands cannot work without."""
    if config.tenants_file is None:
        raise RuntimeError("TENANTS_FILE must be set, to the file that contentgun-assets reads.")
    if not config.tenants_file.parent.is_dir():
        raise RuntimeError(f"{config.tenants_file}: TENANTS_FILE names a folder that is missing.")
    if len(config.internal_key) < MIN_INTERNAL_KEY_LENGTH:
        raise RuntimeError(
            "INTERNAL_KEY must be set, to the one of contentgun-assets, which has at least "
            f"{MIN_INTERNAL_KEY_LENGTH} characters."
        )
    _check_address("ASSETS_BASE_URL", config.assets_base_url, "http://assets:8010")
    if not config.admins:
        raise RuntimeError("ADMIN_EMAILS must name at least one address, separated by commas.")
    for address in config.admins:
        if not is_address(address):
            raise RuntimeError(f"ADMIN_EMAILS names {address!r}, which is no mail address.")
    if not is_address(normalize(config.contact_email)):
        raise RuntimeError(
            "CONTACT_EMAIL must be the address that customers write to, such as "
            "hello@contentgun.example."
        )
    if config.help_video_url:
        _check_address(
            "HELP_VIDEO_URL",
            config.help_video_url,
            "https://app.contentgun.example/media/setup.mp4",
        )
    _check_stripe(config)
    _check_mail(config)


settings = Settings()
