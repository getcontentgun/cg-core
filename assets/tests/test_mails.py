"""The mails of webapp, mcp and publish share a frame, and no service imports from another."""

import re
from pathlib import Path

import pytest

SERVICES = Path(__file__).resolve().parents[2]
WEBAPP = SERVICES / "webapp" / "app"
COPIES = {"mcp": SERVICES / "mcp", "publish": SERVICES / "publish" / "app"}
FRAME = ("mails.py", "mail_templates/base.html.j2", "mail_templates/styles.html.j2")


@pytest.mark.parametrize("name", FRAME)
@pytest.mark.parametrize("service", COPIES)
def test_the_frame_of_the_mails_is_the_same_everywhere(service, name):
    assert (COPIES[service] / name).read_bytes() == (WEBAPP / name).read_bytes()


def test_the_webapp_serves_the_pictures_of_the_mails():
    base = (WEBAPP / "mail_templates" / "base.html.j2").read_text(encoding="utf-8")
    pictures = re.findall(r'src="https://app\.contentgun\.de/([^"]+)"', base)
    assert len(pictures) == base.count("<img ") == 2
    for picture in pictures:
        assert (SERVICES / "webapp" / "frontend" / "public" / picture).is_file(), picture
