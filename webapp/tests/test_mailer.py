import logging
import smtplib
import ssl
from datetime import UTC, datetime

import pytest

from app.login import Login
from app.mailer import Mailer
from tests.conftest import ADMIN, settings_for, text_of, visible

SMTP = {
    "mail": "smtp",
    "mail_from": "ContentGun <login@contentgun.example>",
    "smtp_host": "smtp.example",
}
NOON = datetime(2026, 7, 1, 12, 30, tzinfo=UTC).timestamp()
LOGIN = Login("id", ADMIN, "ABCD", NOON, code="123456")


class MailServer:
    """Takes the place of the clients of smtplib and records what is done with them."""

    def __init__(self):
        self.steps = []
        self.messages = []
        self.error = None

    def client(self, kind):
        def connect(host, port, timeout, context=None):
            assert timeout == 20
            self.steps.append((kind, host, port, self._verifies(context)))
            return self

        return connect

    @staticmethod
    def _verifies(context):
        return (
            context is not None
            and context.check_hostname
            and context.verify_mode == ssl.CERT_REQUIRED
        )

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.steps.append("quit")

    def starttls(self, context):
        self.steps.append(("starttls", self._verifies(context)))

    def login(self, user, password):
        self.steps.append(("login", user, password))

    def send_message(self, message):
        if self.error is not None:
            raise self.error
        self.messages.append(message)


@pytest.fixture
def server(monkeypatch):
    fake = MailServer()
    monkeypatch.setattr(smtplib, "SMTP", fake.client("SMTP"))
    monkeypatch.setattr(smtplib, "SMTP_SSL", fake.client("SMTP_SSL"))
    return fake


def test_the_mail_has_the_code_and_says_how_long_it_works(tmp_path, server, caplog):
    caplog.set_level(logging.INFO)
    Mailer(settings_for(tmp_path, **SMTP)).send_code(LOGIN)
    (message,) = server.messages
    assert (message["To"], message["From"]) == (ADMIN, "ContentGun <login@contentgun.example>")
    assert message["Subject"] == "Dein Anmeldecode für ContentGun"
    assert message["Auto-Submitted"] == "auto-generated"
    body = text_of(message)
    assert "\n123456\n" in body
    assert "Kennung der Anmeldung: ABCD" in body
    # Where the customers are, so in summer two hours ahead of UTC.
    assert "gilt bis 14:30 Uhr" in body
    assert caplog.messages == ["Sent a sign-in code to a…@contentgun.example."]


def test_the_html_says_what_the_text_says(tmp_path, server):
    Mailer(settings_for(tmp_path, **SMTP)).send_code(LOGIN)
    (message,) = server.messages
    shown = visible(message)
    for line in text_of(message).splitlines():
        assert line in shown


@pytest.mark.parametrize(
    ("changes", "steps"),
    [
        ({}, [("SMTP", "smtp.example", 587, False), ("starttls", True), "quit"]),
        ({"smtp_security": "tls"}, [("SMTP_SSL", "smtp.example", 465, True), "quit"]),
        (
            {"smtp_port": 2525, "smtp_user": "user", "smtp_password": "secret"},
            [
                ("SMTP", "smtp.example", 2525, False),
                ("starttls", True),
                ("login", "user", "secret"),
                "quit",
            ],
        ),
    ],
)
def test_a_mail_goes_out_encrypted_only(tmp_path, server, changes, steps):
    Mailer(settings_for(tmp_path, **SMTP, **changes)).send_code(LOGIN)
    assert server.steps == steps


def test_a_mail_that_fails_is_logged_without_the_address(tmp_path, server, caplog):
    server.error = smtplib.SMTPRecipientsRefused({ADMIN: (550, b"no such user")})
    Mailer(settings_for(tmp_path, **SMTP)).send_code(LOGIN)
    assert caplog.messages == ["Could not send a sign-in code: SMTPRecipientsRefused"]


def test_mail_console_writes_the_code_to_the_log(tmp_path, server, caplog):
    Mailer(settings_for(tmp_path)).send_code(LOGIN)
    assert caplog.messages == [
        "MAIL=console, so no mail goes out. The code for the sign-in ABCD is 123456."
    ]
    assert server.steps == []
