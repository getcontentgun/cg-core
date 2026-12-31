"""The frame of every mail, the same file in webapp, mcp and publish."""

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

from css_inline import CSSInliner
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

logger = logging.getLogger(__name__)

FOOTER = {
    "de": (
        "ContentGun hat diese E-Mail automatisch verschickt. Sie ist keine Werbung und kein "
        "Newsletter und enthält deshalb keinen Link zum Abbestellen."
    ),
    "en": (
        "ContentGun sent this email automatically. It is neither advertising nor a newsletter, so "
        "there is no link to unsubscribe."
    ),
}

_environment = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "mail_templates"),
    autoescape=select_autoescape(enabled_extensions=("html.j2",)),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_inliner = CSSInliner(keep_style_tags=True, load_remote_stylesheets=False)


def compose(
    template: str,
    languages: Sequence[str],
    values: Mapping[str, object],
    *,
    subject: str,
    sender: str,
    to: str,
) -> EmailMessage:
    """A mail from <template>.txt.j2 and <template>.html.j2, with the footer in its languages."""
    footer = [FOOTER[language] for language in languages]
    frame = {"subject": subject, "languages": languages, "footer": footer}
    text = _environment.get_template(f"{template}.txt.j2").render(values)
    html = _environment.get_template(f"{template}.html.j2").render({**values, **frame})
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = to
    message["Date"] = format_datetime(datetime.now(UTC))
    message["Message-ID"] = make_msgid(domain="contentgun.invalid")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content("\n\n".join([text, *footer]) + "\n")
    message.add_alternative(_with_inline_styles(html), subtype="html", cte="quoted-printable")
    return message


def _with_inline_styles(html: str) -> str:
    """Gmail does not take every <style>, so what can be goes into the tags. The block stays as
    well, for the dark mode."""
    try:
        return _inliner.inline(html)
    except Exception as exc:
        logger.warning("Could not put the styles into the tags of a mail: %s", type(exc).__name__)
        return html
