import logging
import re
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from html import unescape

import pytest

from app.notify import Notifier, failure_mail, reminder_mail
from app.store import Claim, Grant, Link, Target
from tests.conftest import connection_of, post_of, settings_for

WINTER = int(datetime(2026, 12, 24, 17, 30, tzinfo=UTC).timestamp())
SUMMER = int(datetime(2026, 7, 1, 10, tzinfo=UTC).timestamp())
SMTP = {
    "mail": "smtp",
    "mail_from": "ContentGun <login@contentgun.example>",
    "smtp_host": "smtp.example",
}


class MailServer:
    """Takes the place of the clients of smtplib and records what is done with them."""

    def __init__(self):
        self.steps = []
        self.messages: list[EmailMessage] = []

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
        self.steps.append("send")
        self.messages.append(message)


@pytest.fixture
def server(monkeypatch):
    fake = MailServer()
    monkeypatch.setattr(smtplib, "SMTP", fake.client("SMTP"))
    monkeypatch.setattr(smtplib, "SMTP_SSL", fake.client("SMTP_SSL"))
    return fake


def text_of(message: EmailMessage) -> str:
    return message.get_body(("plain",)).get_content()


def html_of(message: EmailMessage) -> str:
    return message.get_body(("html",)).get_content()


def visible(message: EmailMessage) -> str:
    """What the HTML of a mail says, without its tags and on one line."""
    html = html_of(message)
    body = re.sub(r"<!--.*?-->|<[^>]+>", " ", html[html.index("<body") :], flags=re.S)
    return " ".join(unescape(body).split())


def claim_of(channel="instagram", status="failed", error="Meta said no.", **changes):
    target = Target(channel, status=status, error=error)
    return Claim(post_of(targets=(target,), **changes), channel)


async def test_a_failure_is_told_in_german_and_in_english(tmp_path, server):
    notifier = Notifier(settings_for(tmp_path, **SMTP))
    await notifier.tell(claim_of(publish_at=WINTER), connection_of("acme"))
    (message,) = server.messages
    assert message["To"] == "team@acme.example"
    assert message["From"] == "ContentGun <login@contentgun.example>"
    assert message["Subject"] == (
        "ContentGun: Instagram-Post nicht veröffentlicht / Instagram post not published"
    )
    body = text_of(message)
    german, english = body.split("--------------------")
    for part, when in ((german, "24.12.2026, 18:30 Uhr"), (english, "2026-12-24 18:30")):
        assert f"{when} (Europe/Berlin)" in part
        for detail in ("First line of the caption", "po_1", "acme", "Instagram", "Meta said no."):
            assert detail in part
    assert "nicht auf Instagram erschienen" in german
    assert "did not go out on Instagram" in english
    assert "And the rest" not in body


async def test_an_unknown_outcome_asks_to_look_at_the_account(tmp_path, server):
    notifier = Notifier(settings_for(tmp_path, **SMTP))
    claim = claim_of("facebook", "unknown", publish_at=SUMMER)
    await notifier.tell(claim, connection_of("acme"))
    (message,) = server.messages
    assert message["Subject"] == (
        "ContentGun: Bitte Facebook-Post prüfen / Please check your Facebook post"
    )
    body = text_of(message)
    assert "01.07.2026, 12:00 Uhr (Europe/Berlin)" in body
    assert "Acme GmbH" in body
    assert "Bitte sieh auf dem Account nach." in body
    assert "Please look at the account." in body


async def test_a_post_that_is_out_in_part_tells_what_to_add(tmp_path, server):
    target = Target(
        "facebook",
        status="published",
        permalink="https://www.facebook.com/1",
        label_error="Meta said no.",
        cover_error="The file could not be fetched from the storage.",
        comment_error="Meta did not answer in time.",
    )
    post = post_of(targets=(target,), first_comment="Read more", publish_at=WINTER)
    notifier = Notifier(settings_for(tmp_path, **SMTP))
    await notifier.tell(Claim(post, "facebook"), connection_of("acme"))
    (message,) = server.messages
    assert message["Subject"] == (
        "ContentGun: Facebook-Post unvollständig / Facebook post incomplete"
    )
    german, english = text_of(message).split("--------------------")
    assert "24.12.2026, 18:30 Uhr (Europe/Berlin)" in german
    for line in (
        "  Adresse:   https://www.facebook.com/1",
        "  KI-Label: Meta said no.",
        "  Titelbild: The file could not be fetched from the storage.",
        "  Erster Kommentar: Meta did not answer in time.",
        "  Text des Kommentars: Read more",
    ):
        assert line in german.splitlines()
    for line in (
        "  Address: https://www.facebook.com/1",
        "  AI label: Meta said no.",
        "  Cover: The file could not be fetched from the storage.",
        "  First comment: Meta did not answer in time.",
        "  Text of the comment: Read more",
    ):
        assert line in english.splitlines()


async def test_a_post_that_is_out_in_part_leaves_out_what_worked(tmp_path, server):
    target = Target("facebook", status="published", label_status="failed", label_error="No.")
    post = post_of(targets=(target,), first_comment="Read more")
    notifier = Notifier(settings_for(tmp_path, **SMTP))
    await notifier.tell(Claim(post, "facebook"), connection_of("acme"))
    body = text_of(server.messages[0])
    assert "KI-Label: No." in body and "Kommentar" not in body


@pytest.mark.parametrize(
    ("changes", "steps"),
    [
        (
            {"smtp_user": "mailer", "smtp_password": "secret"},
            [
                ("SMTP", "smtp.example", 587, False),
                ("starttls", True),
                ("login", "mailer", "secret"),
                "send",
                "quit",
            ],
        ),
        ({"smtp_security": "TLS"}, [("SMTP_SSL", "smtp.example", 465, True), "send", "quit"]),
        (
            {"smtp_port": "2525"},
            [("SMTP", "smtp.example", 2525, False), ("starttls", True), "send", "quit"],
        ),
    ],
)
async def test_mail_goes_out_encrypted_only(tmp_path, server, changes, steps):
    notifier = Notifier(settings_for(tmp_path, **(SMTP | changes)))
    await notifier.tell(claim_of(), connection_of("acme"))
    assert server.steps == steps


GRANT = Grant("acme", "linkedin", "1", "Ada Acme", "team@acme.example", 1, WINTER)
LINK = Link("acme", "linkedin", "the-state", "team@acme.example", SUMMER)


async def test_a_reminder_brings_the_link_to_agree_again(tmp_path, server):
    config = settings_for(tmp_path, public_api_url="https://api.example", **SMTP)
    await Notifier(config).remind(GRANT, LINK)
    (message,) = server.messages
    assert message["To"] == "team@acme.example"
    assert message["Subject"] == (
        "ContentGun: LinkedIn bitte neu verbinden / Please connect LinkedIn again"
    )
    german, english = text_of(message).split("--------------------")
    for part, until, link_until in (
        (german, "bis zum 24.12.2026", "bis zum 01.07.2026"),
        (english, "until 2026-12-24", "until 2026-07-01"),
    ):
        assert until in part and link_until in part
        assert "Ada Acme" in part
        assert "  https://api.example/connect/linkedin/the-state" in part.splitlines()


async def test_an_ended_consent_says_what_is_deleted_and_when(tmp_path, server):
    grant = Grant("acme", "youtube", "1", "Acme Films", "team@acme.example", 1, None, WINTER)
    link = Link("acme", "youtube", "the-state", "team@acme.example", SUMMER)
    config = settings_for(tmp_path, public_api_url="https://api.example", **SMTP)
    await Notifier(config).remind(grant, link)
    (message,) = server.messages
    assert message["Subject"] == (
        "ContentGun: YouTube bitte neu verbinden / Please connect YouTube again"
    )
    german, english = text_of(message).split("--------------------")
    for part, details in (
        (
            german,
            ("nicht mehr veröffentlichen", "bis zum 01.07.2026", "löscht ContentGun am 31.12.2026"),
        ),
        (
            english,
            ("can no longer publish", "until 2026-07-01", "ContentGun deletes on 2026-12-31"),
        ),
    ):
        for detail in (*details, "Acme Films", "YouTube"):
            assert detail in part
        assert "  https://api.example/connect/youtube/the-state" in part.splitlines()


SENDER = "ContentGun <login@contentgun.example>"
ADDRESS = "https://api.example/connect/youtube/the-state"
ENDED = Grant("acme", "youtube", "1", "Acme Films", "team@acme.example", 1, None, WINTER)
INCOMPLETE = Target(
    "facebook",
    status="published",
    permalink="https://www.facebook.com/1",
    label_error="Meta said no.",
    cover_error="The file could not be fetched from the storage.",
    comment_error="Meta did not answer in time.",
)


def incomplete_mail(target: Target = INCOMPLETE, **changes) -> EmailMessage:
    claim = Claim(post_of(targets=(target,), **changes), "facebook")
    return failure_mail(claim, connection_of("acme"), SENDER)


@pytest.mark.parametrize(
    "message",
    [
        failure_mail(claim_of(), connection_of("acme"), SENDER),
        failure_mail(claim_of(status="unknown"), connection_of("acme"), SENDER),
        incomplete_mail(first_comment="Read more"),
        incomplete_mail(Target("facebook", status="published", label_error="No.")),
        reminder_mail(GRANT, LINK, ADDRESS, SENDER),
        reminder_mail(ENDED, LINK, ADDRESS, SENDER),
    ],
    ids=["failed", "unknown", "incomplete", "incomplete-without-address", "reminder", "ended"],
)
def test_the_html_says_what_the_text_says(message):
    shown = visible(message)
    for line in text_of(message).replace("--------------------", "").splitlines():
        assert " ".join(line.split()) in shown


@pytest.mark.parametrize("grant", [GRANT, ENDED], ids=["reminder", "ended"])
def test_the_link_is_a_button_and_stands_below_it_to_be_copied(grant):
    message = reminder_mail(grant, LINK, ADDRESS, SENDER)
    assert html_of(message).count(f'href="{ADDRESS}"') == 2
    assert f"kopiere bitte diesen Link in deinen Browser: {ADDRESS}" in visible(message)
    assert f"please copy this link into your browser: {ADDRESS}" in visible(message)


def test_the_post_has_a_button_only_with_an_address():
    assert html_of(incomplete_mail()).count('href="https://www.facebook.com/1"') == 2
    assert "href=" not in html_of(incomplete_mail(Target("facebook", status="published")))


def test_what_comes_from_a_post_or_a_platform_brings_no_markup_along():
    claim = claim_of(error='<a href="https://evil.example">Fix it</a>', text="<b>5 & 6</b>")
    message = failure_mail(claim, connection_of("acme"), SENDER)
    assert "<b>" not in html_of(message) and "<a " not in html_of(message)
    assert "Post: <b>5 & 6</b> ID:" in visible(message)
    assert "  Post:      <b>5 & 6</b>\n" in text_of(message)


def test_a_comment_keeps_its_lines():
    message = incomplete_mail(first_comment="Read more\nin the bio")
    assert "Read more<br>in the bio" in html_of(message)
    assert "  Text des Kommentars: Read more\nin the bio\n" in text_of(message)


async def test_mail_console_writes_a_line_without_the_text(tmp_path, server, caplog):
    caplog.set_level(logging.INFO)
    notifier = Notifier(settings_for(tmp_path))
    await notifier.tell(claim_of(), connection_of("acme"))
    await notifier.remind(GRANT, LINK)
    assert server.steps == []
    assert [record.getMessage() for record in caplog.records] == [
        "MAIL=console, so no mail goes out about tenant=acme channel=instagram post=po_1",
        "MAIL=console, so no mail goes out about the consent of tenant=acme channel=linkedin",
    ]
