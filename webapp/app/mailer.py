import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from app.config import Settings
from app.login import Login
from app.mails import compose
from app.rules import mask
from app.tenants import LOCAL_ZONE

logger = logging.getLogger(__name__)

TIMEOUT_S = 20
SMTP_PORTS = {"starttls": 587, "tls": 465}

CODE_SUBJECT = "Dein Anmeldecode für ContentGun"


def code_mail(login: Login, sender: str) -> EmailMessage:
    return compose(
        "code",
        ("de",),
        {
            "code": login.code,
            "reference": login.reference,
            "time": f"{datetime.fromtimestamp(login.expires, LOCAL_ZONE):%H:%M}",
        },
        subject=CODE_SUBJECT,
        sender=sender,
        to=login.address,
    )


class Mailer:
    """Sends the codes of the login. With MAIL=console, for development, they go to the log."""

    def __init__(self, config: Settings):
        self._config = config

    def send_code(self, login: Login) -> None:
        """Runs after the answer has gone out, so that how long it takes tells nobody whether the
        address may sign in."""
        if self._config.mail == "console":
            logger.warning(
                "MAIL=console, so no mail goes out. The code for the sign-in %s is %s.",
                login.reference,
                login.code,
            )
            return
        try:
            self._send(code_mail(login, self._config.mail_from))
        except Exception as exc:
            # Only the type: a refused recipient comes back with the address in its message.
            logger.error("Could not send a sign-in code: %s", type(exc).__name__)
            return
        logger.info("Sent a sign-in code to %s.", mask(login.address))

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
