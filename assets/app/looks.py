"""What the CSS of a bundle says about its look: the colors it names, and the themes its templates
take. By convention only, so a bundle that does it another way just has none."""

import re

COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
ROOT = re.compile(r":root\s*\{([^}]*)\}")
PROPERTY = re.compile(r"--([\w-]+)\s*:\s*([^;]+)")
REFERENCE = re.compile(r"var\(\s*--([\w-]+)\s*(?:,\s*([^()]+?)\s*)?\)")
COLOR = re.compile(r"#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})|(?:rgb|hsl)a?\([^()]+\)")
THEME = re.compile(r"\[data-theme=[\"']?([a-z0-9-]+)[\"']?\]")
MAX_REFERENCES = 8


def colors_of(css: str) -> dict[str, str]:
    """The custom properties of the first :root that hold a color, by their name without the
    hyphens in front. One that refers to another has the color of that one."""
    root = ROOT.search(COMMENT.sub("", css))
    values = dict(PROPERTY.findall(root.group(1))) if root else {}

    def resolved(value: str) -> str:
        for _ in range(MAX_REFERENCES):
            reference = REFERENCE.fullmatch(value.strip())
            if reference is None:
                break
            name, fallback = reference.groups()
            value = values.get(name, fallback or "")
        return value.strip()

    colors = {name: resolved(value) for name, value in values.items()}
    return {name: color for name, color in colors.items() if COLOR.fullmatch(color)}


def themes_of(css: str, default: str | None) -> tuple[str, ...]:
    """The values a field called theme takes: the default first, then every other one that the CSS
    selects with data-theme."""
    found = THEME.findall(COMMENT.sub("", css))
    return tuple(dict.fromkeys(theme for theme in (default, *found) if theme))
