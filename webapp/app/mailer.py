import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from app.config import Settings
from app.login import Login
from app.mails import compose
from app.payments import ENDED, FAILED, INVOICE_PROBLEM, Payment
from app.rules import mask
from app.store import Tenant
from app.tenants import LOCAL_ZONE

logger = logging.getLogger(__name__)

TIMEOUT_S = 20
SMTP_PORTS = {"starttls": 587, "tls": 465}

CODE_SUBJECT = "Dein Anmeldecode für ContentGun"
PAYMENT_SUBJECTS = {
    FAILED: "Zahlung gescheitert",
    INVOICE_PROBLEM: "Problem mit der Rechnung",
    ENDED: "Abo beendet",
}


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


def payment_mail(tenant: Tenant, payment: Payment, page: str, sender: str, to: str) -> EmailMessage:
    """What an admin has to know about the payment of a tenant. page is where it is managed."""
    company = tenant.company or tenant.name
    title = PAYMENT_SUBJECTS[payment.state]
    return compose(
        "payment",
        ("de",),
        {
            "title": title,
            "state": payment.state,
            "problem": payment.problem,
            "company": company,
            "page": page,
        },
        subject=f"{title}: {company}",
        sender=sender,
        to=to,
    )


class Mailer:
    """Sends the codes of the login, and to the admins what is wrong with a payment. With
    MAIL=console, for development, both go to the log."""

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

    def send_payment(self, tenant: Tenant, payment: Payment) -> None:
        config = self._config
        if config.mail == "console":
            logger.warning(
                "MAIL=console, so no mail goes out. The payment of %s is %s.",
                tenant.name,
                payment.state,
            )
            return
        page = f"{config.public_app_url}/customers/{tenant.name}/plan"
        for admin in config.admins:
            try:
                self._send(payment_mail(tenant, payment, page, config.mail_from, admin))
            except Exception as exc:
                logger.error(
                    "Could not send a mail about the payment of %s: %s",
                    tenant.name,
                    type(exc).__name__,
                )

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
