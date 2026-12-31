import pytest

from app import templating
from app.looks import colors_of, themes_of
from app.templating import TemplateRegistry
from tests.conftest import BUILTIN_DIR, BUNDLE, template_toml, write_bundle

THEMED = (
    'formats = ["4:5"]\nfields = ["headline", "theme"]\n'
    '[defaults]\ntheme = "light"\n[samples]\nheadline = "Hallo"\n'
)


def test_the_colors_are_those_of_the_first_root():
    css = """
    /* :root { --color-old: #111111; } */
    :root {
      --color-background: #1e2a36; /* --color-dead: #222222; */
      --surface: rgba(10, 20, 30, 0.5);
      --padding: 96px;
      --line: 2px solid #333333;
      --last: #abc
    }
    :root[data-theme="dark"] { --color-background: #000000; }
    """
    assert colors_of(css) == {
        "color-background": "#1e2a36",
        "surface": "rgba(10, 20, 30, 0.5)",
        "last": "#abc",
    }


def test_a_color_that_refers_to_another_one_is_resolved():
    css = """:root {
      --color-accent: #f2b33d;
      --color-headline: var(--color-accent);
      --color-logo: var( --color-headline );
      --color-mark: var(--missing, #ffffff);
      --color-lost: var(--missing);
      --color-circle: var(--color-circle);
    }"""
    assert colors_of(css) == {
        "color-accent": "#f2b33d",
        "color-headline": "#f2b33d",
        "color-logo": "#f2b33d",
        "color-mark": "#ffffff",
    }


@pytest.mark.parametrize("css", ["", "body { color: #111111; }"])
def test_css_without_a_root_has_no_colors(css):
    assert colors_of(css) == {}


def test_the_default_theme_comes_first_and_none_comes_twice():
    css = """
    /* [data-theme="gone"] */
    :root[data-theme="dark"] { --a: 1; }
    :root[data-theme='light'] .x, :root[data-theme=blue] { --a: 2; }
    """
    assert themes_of(css, "light") == ("light", "dark", "blue")
    assert themes_of(css, None) == ("dark", "light", "blue")
    assert themes_of("", None) == ()


def bundle_of(root, name="mini"):
    return TemplateRegistry.load(root).bundle(name)


def test_only_a_template_with_the_field_has_themes(tmp_path):
    folder = write_bundle(tmp_path, templates={"card": THEMED, "quote": template_toml()})
    (folder / "_base").mkdir()
    (folder / "_base" / "base.css").write_text(':root[data-theme="dark"] {}', encoding="utf-8")
    (folder / "card" / "template.css").write_text(':root[data-theme="blue"] {}', encoding="utf-8")
    bundle = bundle_of(tmp_path)
    assert bundle.specs["card"].themes == ("light", "dark", "blue")
    assert bundle.specs["quote"].themes == ()


def test_the_built_in_bundle_names_its_colors():
    colors = TemplateRegistry.load(BUILTIN_DIR).bundle(BUNDLE).colors
    assert colors["color-background"] == "#1e2a36"
    assert colors["color-accent"] == "#f2b33d"
    assert "headline-max" not in colors


def test_the_revision_changes_with_every_file_of_the_bundle(tmp_path):
    folder = write_bundle(tmp_path, templates={"card": template_toml()})
    seen = [bundle_of(tmp_path).revision]
    assert bundle_of(tmp_path).revision == seen[0]

    (folder / "card" / "template.css").write_text("h1 { color: red; }", encoding="utf-8")
    seen.append(bundle_of(tmp_path).revision)
    (folder / "assets").mkdir(exist_ok=True)
    (folder / "assets" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    seen.append(bundle_of(tmp_path).revision)
    (folder / "assets" / "logo.svg").rename(folder / "assets" / "mark.svg")
    seen.append(bundle_of(tmp_path).revision)
    assert len(set(seen)) == len(seen)

    (folder / ".DS_Store").write_bytes(b"\0")
    assert bundle_of(tmp_path).revision == seen[-1]


def test_the_revision_changes_with_the_service(tmp_path, monkeypatch):
    write_bundle(tmp_path, templates={"card": template_toml()})
    before = bundle_of(tmp_path).revision
    monkeypatch.setattr(templating, "__version__", "99.0.0")
    assert bundle_of(tmp_path).revision != before
