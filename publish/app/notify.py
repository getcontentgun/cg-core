import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import Settings
from app.mails import compose
from app.store import FAILED, NAMES, PUBLISHED, UNKNOWN, Claim, Connection, Grant, Link
from app.times import LOCAL_ZONE, local

logger = logging.getLogger(__name__)

TIMEOUT_S = 20
SMTP_PORTS = {"starttls": 587, "tls": 465}

# Nobody knows here which of the two they read, so every mail says it in both.
LANGUAGES = ("de", "en")
MAILS = {
    FAILED: (
        "failed",
        "ContentGun: {channel}-Post nicht veröffentlicht / {channel} post not published",
    ),
    UNKNOWN: (
        "unknown",
        "ContentGun: Bitte {channel}-Post prüfen / Please check your {channel} post",
    ),
    PUBLISHED: (
        "incomplete",
        "ContentGun: {channel}-Post unvollständig / {channel} post incomplete",
    ),
}
REMINDER_SUBJECT = "ContentGun: {channel} bitte neu verbinden / Please connect {channel} again"


def failure_mail(claim: Claim, connection: Connection | Grant, sender: str) -> EmailMessage:
    """What the one who connected a tenant is told about a target that did not work out, or not in
    full."""
    post, target = claim.post, claim.target
    template, subject = MAILS[target.status]
    accounts = {account.channel: account.name for account in connection.channels}
    channel = NAMES[claim.channel]
    when = local(post.publish_at)
    return compose(
        template,
        LANGUAGES,
        {
            "channel": channel,
            "account": accounts.get(claim.channel, "-"),
            "post": post,
            "target": target,
            "when_de": when.strftime("%d.%m.%Y, %H:%M Uhr"),
            "when_en": when.strftime("%Y-%m-%d %H:%M"),
            "zone": LOCAL_ZONE.key,
        },
        subject=subject.format(channel=channel),
        sender=sender,
        to=connection.notify,
    )


def reminder_mail(grant: Grant, link: Link, address: str, sender: str) -> EmailMessage:
    """What the one who connected an account is told before its owner has to agree again, or once
    the consent has ended. address is that of the link."""
    template, last = "reminder", grant.until
    if grant.ended_at is not None:
        template, last = "ended", grant.kept_until
    channel = NAMES[grant.channel]
    until, link_until = local(last), local(link.expires_at)
    return compose(
        template,
        LANGUAGES,
        {
            "channel": channel,
            "account": grant.name,
            "link": address,
            "until_de": until.strftime("%d.%m.%Y"),
            "until_en": until.strftime("%Y-%m-%d"),
            "link_until_de": link_until.strftime("%d.%m.%Y"),
            "link_until_en": link_until.strftime("%Y-%m-%d"),
        },
        subject=REMINDER_SUBJECT.format(channel=channel),
        sender=sender,
        to=grant.notify,
    )


class Notifier:
    """Tells who connected a tenant that a target did not work out, or not in full, and that the
    consent for an account is about to end or has ended: by mail, or with MAIL=console by a line in
    the log, which leaves out the text of the post and the link."""

    def __init__(self, config: Settings):
        self._config = config

    async def tell(self, claim: Claim, connection: Connection | Grant) -> None:
        if self._config.mail == "console":
            logger.info(
                "MAIL=console, so no mail goes out about tenant=%s channel=%s post=%s",
                claim.post.tenant,
                claim.channel,
                claim.post.id,
            )
            return
        message = failure_mail(claim, connection, self._config.mail_from)
        await asyncio.to_thread(self._send, message)

    async def remind(self, grant: Grant, link: Link) -> None:
        if self._config.mail == "console":
            logger.info(
                "MAIL=console, so no mail goes out about the consent of tenant=%s channel=%s",
                grant.tenant,
                grant.channel,
            )
            return
        address = self._config.connect_url(link.channel, link.state)
        message = reminder_mail(grant, link, address, self._config.mail_from)
        await asyncio.to_thread(self._send, message)

    def _send(self, message: EmailMessage) -> None:
        config = self._config
        port = config.smtp_port or SMTP_PORTS[config.smtp_security]
        host = config.smtp_host.strip()
        # smtplib falls back to an unverified context unless it is handed this one.
        context = ssl.create_default_context()
        if config.smtp_security == "tls":
            client = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_S, context=context)
        else:
            client = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
        with client:
            if config.smtp_security == "starttls":
                client.starttls(context=context)
            if config.smtp_user:
                client.login(config.smtp_user.strip(), config.smtp_password)
            client.send_message(message)
