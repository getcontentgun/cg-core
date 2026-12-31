import re
from email.message import EmailMessage

import pytest

from app import mails
from app.mails import FOOTER, compose
from tests.conftest import html_of, text_of, visible

VALUES = {"code": "123456", "reference": "ABCD", "time": "14:30"}


def tag_of(html: str, name: str) -> str:
    """The first tag of a class."""
    return re.search(rf'<[^>]*class="{name}"[^>]*>', html).group()


def mail(languages=("de",), **changes) -> EmailMessage:
    return compose(
        "code",
        languages,
        VALUES | changes,
        subject="Dein Code",
        sender="ContentGun <login@contentgun.example>",
        to="team@acme.example",
    )


def test_a_mail_has_a_text_and_an_html_version():
    message = mail()
    assert message.get_content_type() == "multipart/alternative"
    assert [part.get_content_type() for part in message.iter_parts()] == ["text/plain", "text/html"]
    assert message["Subject"] == "Dein Code"
    assert message["From"] == "ContentGun <login@contentgun.example>"
    assert message["To"] == "team@acme.example"
    assert message["Auto-Submitted"] == "auto-generated"
    assert message["Date"] and message["Message-ID"]


@pytest.mark.parametrize("languages", [("de",), ("en",), ("de", "en")])
def test_the_footer_comes_last_in_every_language_of_the_mail(languages):
    message = mail(languages)
    footer = [FOOTER[language] for language in languages]
    assert text_of(message).endswith("\n\n" + "\n\n".join(footer) + "\n")
    assert visible(message).endswith(" ".join(footer))
    assert f'<html lang="{languages[0]}"' in html_of(message)


def test_the_styles_are_in_the_tags_for_clients_that_drop_the_block():
    html = html_of(mail())
    assert "color: #0d0f01" in tag_of(html, "content")
    assert "background-color: #f6f5f3" in tag_of(html, "code")
    assert "display: none" in tag_of(html, "logo-dark")
    assert "display: none" not in tag_of(html, "logo-light")


def test_the_dark_mode_is_in_the_block_only():
    html = html_of(mail())
    assert '<meta name="color-scheme" content="light dark">' in html
    assert '<meta name="supported-color-schemes" content="light dark">' in html
    block, body = html.split("</style>")
    assert "@media (prefers-color-scheme: dark)" in block
    assert "#1c1c1e" in block and "#1c1c1e" not in body


def test_a_value_brings_no_markup_along():
    message = mail(code="<b>1</b>")
    assert "<b>" not in html_of(message)
    assert "<b>1</b>" in visible(message)
    assert "\n<b>1</b>\n" in text_of(message)


def test_a_mail_goes_out_without_styles_in_the_tags_rather_than_not_at_all(monkeypatch, caplog):
    class Broken:
        def inline(self, html):
            raise ValueError("no such style: 123456")

    monkeypatch.setattr(mails, "_inliner", Broken())
    html = html_of(mail())
    assert '<p class="code">123456</p>' in html and "<style>" in html
    assert caplog.messages == ["Could not put the styles into the tags of a mail: ValueError"]
