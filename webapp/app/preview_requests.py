"""The render requests behind the previews, made from what contentgun-assets says about the
templates of a bundle. A test in assets/tests sends every one of them there. Standard library only,
so that this test can load the file alone.

A template is given as one mapping here: its entry in GET /v1/templates, with a plain list of its
formats, and the one in GET /v1/guide."""

import base64
import re
import struct
import zlib
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

CAROUSEL = ("carousel-cover", "carousel-content", "carousel-closing")
SQUARE = "1:1"
# Templates that are about a photo although their name does not say so.
PHOTO_TEMPLATES = frozenset(
    {"card-photo", "card-people", "card-speaker", "moment", "video-thumbnail"}
)

# The colors of a bundle that can stand for it, the best first.
ACCENTS = ("color-accent", "emphasis", "color-quote-mark", "color-headline")
GRAY = "#888888"
HEX = re.compile(r"#([0-9a-f]{3}|[0-9a-f]{6})", re.IGNORECASE)
PHOTO_WIDTH, PHOTO_HEIGHT = 1600, 1000
STRIPE = 40
# How much of the color is left in the two kinds of stripes. The rest is white.
TINTS = (0.10, 0.16)


def wants_photo(template: Mapping[str, Any]) -> bool:
    """Whether a card of the template is nothing without a photo."""
    name = template["name"]
    return template["accepts_image"] and ("image" in name or name in PHOTO_TEMPLATES)


def card(template: Mapping[str, Any], fmt: str, colors: Mapping[str, str]) -> dict[str, Any]:
    """The template with its samples."""
    body = {"template": template["id"], "format": fmt, **template["samples"]}
    return body | (template["code_sample"] or {}) | _photo(template, colors)


def slides(
    example: Mapping[str, Any] | None,
    templates: Sequence[Mapping[str, Any]],
    colors: Mapping[str, str],
) -> list[dict[str, Any]]:
    """The example carousel of a bundle, slide by slide, square if every slide can be. A bundle
    without one shows its carousel templates with their samples instead. The numbers and the handle
    are left to whoever renders an example. Empty if there is nothing to make a carousel of."""
    if example is None:
        by_name = {template["name"]: template for template in templates}
        shown = [by_name[name] for name in CAROUSEL if name in by_name]
        parts = [(template, template["samples"], None) for template in shown]
    else:
        by_id = {template["id"]: template for template in templates}
        parts = [
            (by_id[slide["template"]], slide["fields"], slide["icon_name"])
            for slide in example["slides"]
        ]
    shared = [
        fmt
        for fmt in (parts[0][0]["formats"] if parts else ())
        if all(fmt in template["formats"] for template, _, _ in parts)
    ]
    if len(parts) < 2 or not shared:
        return []
    bodies = []
    for number, (template, fields, icon_name) in enumerate(parts, start=1):
        body = {
            "template": template["id"],
            "format": SQUARE if SQUARE in shared else shared[0],
            **fields,
        }
        if "pagination" in template["fields"]:
            body["pagination"] = f"{number}/{len(parts)}"
        if "handle" in template["samples"]:
            body.setdefault("handle", template["samples"]["handle"])
        icon = {} if icon_name is None else {"icon_name": icon_name}
        bodies.append(body | (icon or _photo(template, colors)))
    return bodies


def _photo(template: Mapping[str, Any], colors: Mapping[str, str]) -> dict[str, str]:
    if not wants_photo(template) or template["has_fallback_image"]:
        return {}
    accent = next((colors[name] for name in ACCENTS if name in colors), GRAY)
    return {"image": base64.b64encode(placeholder(accent)).decode("ascii")}


def placeholder(color: str) -> bytes:
    """A PNG that stands where a customer's photo goes: stripes in a light tint of a color."""
    period = 2 * STRIPE
    rows = [
        b"\0" + _packed((x + y) % period < STRIPE for x in range(PHOTO_WIDTH))
        for y in range(period)
    ]
    pixels = b"".join(rows[y % period] for y in range(PHOTO_HEIGHT))
    return b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            _chunk(b"IHDR", struct.pack(">IIBBBBB", PHOTO_WIDTH, PHOTO_HEIGHT, 1, 3, 0, 0, 0)),
            _chunk(b"PLTE", b"".join(_tint(color, share) for share in TINTS)),
            _chunk(b"IDAT", zlib.compress(pixels)),
            _chunk(b"IEND", b""),
        )
    )


def _tint(color: str, share: float) -> bytes:
    digits = (HEX.fullmatch(color) or HEX.fullmatch(GRAY)).group(1)
    if len(digits) == 3:
        digits = "".join(2 * digit for digit in digits)
    return bytes(round(255 - (255 - channel) * share) for channel in bytes.fromhex(digits))


def _packed(bits: Iterable[bool]) -> bytes:
    text = "".join("1" if bit else "0" for bit in bits)
    return int(text, 2).to_bytes(len(text) // 8, "big")


def _chunk(kind: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)
