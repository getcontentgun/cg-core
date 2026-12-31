import fcntl
import re
import sqlite3
import stat
import tomllib
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from app import tenants
from app.store import PUBLISH, Store
from app.tenants_file import (
    LOCK_FILE,
    TENANT_KEYS,
    TenantsFile,
    exported,
    imported,
    parse,
    render,
)
from tests.conftest import ACME, NOW, REFUSAL, SAMPLES, SOLO, STUDIO, fill, key_hash, tenant_of

# What the webapp writes. A test in assets/tests loads the same file with the code that reads it.
SAMPLE = Path(__file__).with_name("tenants.export.toml")
PATH = Path("tenants.toml")
BY_HAND = f"""\
# The tenants of this server
[tenants.studio]
emails = ["Team@Studio.example "] # both of them
api_keys = []

[tenants.acme]
bundles = ["acme-events", "acme"]
default_template = "acme/card"
api_keys = [
    "{key_hash("one").replace("a", "A").replace("shA", "sha")}",
    "{key_hash("two")}",
]
domains = ["ACME.example"]
publish = true
transcribe = false
"""


@pytest.fixture
def file(store, config):
    return TenantsFile(store, config)


def test_the_sample_is_what_the_webapp_writes():
    assert render(exported(SAMPLES)) == SAMPLE.read_bytes()


def test_the_sample_has_every_key():
    tables = tomllib.loads(SAMPLE.read_text(encoding="utf-8"))["tenants"].values()
    assert {key for table in tables for key in table} == TENANT_KEYS


def test_a_locked_tenant_keeps_its_bundles_and_nothing_else():
    open_, locked = exported([replace(SOLO, locked_at=None), SOLO])
    assert (open_.emails, open_.domains, open_.transcribe) == (
        ("team@solo.example",),
        ("solo.example",),
        True,
    )
    assert (locked.api_keys, locked.emails, locked.domains) == ((), (), ())
    assert not (locked.transcribe or locked.publish)
    assert (locked.bundles, locked.default_template) == (("solo",), "solo/card")


def test_a_key_is_in_the_file_only_while_the_api_is_on():
    assert STUDIO.api_keys
    assert [entry.api_keys for entry in exported([STUDIO, replace(STUDIO, api=True)])] == [
        (),
        STUDIO.api_keys,
    ]


def test_an_import_and_an_export_give_the_same_tenants():
    text = render(exported(imported(entry, NOW) for entry in parse(PATH, BY_HAND.encode())))
    assert tomllib.loads(text.decode()) == {
        "tenants": {
            "studio": {"api_keys": [], "emails": ["team@studio.example"]},
            "acme": {
                "api_keys": [key_hash("one"), key_hash("two")],
                "emails": [],
                "domains": ["acme.example"],
                "publish": True,
                "bundles": ["acme-events", "acme"],
                "default_template": "acme/card",
            },
        }
    }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[tenants.acme", "is not valid TOML"),
        ("", "declares no tenant"),
        ("[tenants]", "declares no tenant"),
        ("[tenant.acme]", "has the unknown key 'tenant'"),
        ("[tenants.Acme]", "'Acme' must use lowercase letters"),
        ("[tenants]\nacme = 1", "'acme' must be a table"),
        ("[tenants.acme]\nemail = []", "has the unknown key 'email'"),
        ("[tenants.acme]\nemails = 'a@acme.example'", "must list its emails as strings"),
        ("[tenants.acme]\napi_keys = ['secret']", "has an entry in api_keys that is no hash"),
        ("[tenants.acme]\nemails = ['acme.example']", "address 'acme.example', which is not one"),
        ("[tenants.acme]\ndomains = ['a@acme.example']", "that is no domain name"),
        ("[tenants.acme]\npublish = 'on'", "must set publish to true or false"),
        ("[tenants.acme]\nbundles = []", "lists no bundle in bundles"),
        ("[tenants.acme]\ndefault_template = ' '", "is not a template id"),
        ("[tenants.acme]\ndomains = ['a.example', 'A.example']", "lists a domain twice"),
        (
            "[tenants.acme]\nemails = ['a@a.example']\n[tenants.b]\nemails = ['A@a.example']",
            "'b' shares an email address with tenant 'acme'",
        ),
    ],
)
def test_a_file_is_read_as_strictly_as_contentgun_assets_does(text, message):
    with pytest.raises(RuntimeError, match=re.escape(message)) as error:
        parse(PATH, text.encode())
    assert "secret" not in str(error.value) and "a@acme" not in str(error.value)


def test_a_change_is_written_and_loaded_before_it_is_stored(file, store, config, assets):
    fill(store, config, ACME, STUDIO)
    stored_at_the_reload = []
    reload = file._reload

    def watched():
        other = Store(store.path)
        stored_at_the_reload.append(other.tenants())
        other.close()
        reload()

    file._reload = watched
    file.make(tenants.switch("acme", PUBLISH, False))
    changed = replace(ACME, publish=False)
    assert stored_at_the_reload == [[ACME, STUDIO]]
    assert store.tenants() == [changed, STUDIO]
    assert config.tenants_file.read_bytes() == render(exported([changed, STUDIO]))
    assert assets.loaded == [config.tenants_file.read_bytes()]


def test_everybody_may_read_the_file_and_nothing_else_is_left(file, store, config, assets):
    fill(store, config, ACME)
    config.tenants_file.chmod(0o600)
    file.make(tenants.switch("acme", PUBLISH, False))
    assert stat.S_IMODE(config.tenants_file.stat().st_mode) == 0o644
    assert list(config.tenants_file.parent.iterdir()) == [config.tenants_file]


@pytest.mark.parametrize(
    ("answers", "reloads", "message"),
    [
        ([409], 1, f"^contentgun-assets refused the change. {re.escape(REFUSAL)}$"),
        ([401], 1, "^contentgun-assets refused the change. "),
        ([503], 2, "^contentgun-assets could not reload. .* Nothing was changed.$"),
        ([httpx.ReadTimeout("")], 2, "did not answer in time. Nothing was changed.$"),
        ([httpx.ConnectError("refused")], 2, "be reached: refused. Nothing was changed.$"),
        ([KeyboardInterrupt()], 2, "was interrupted. Nothing was changed.$"),
        ([503, 503], 2, "may have loaded the change. Run `export` once it answers again.$"),
        ([httpx.ReadTimeout(""), 409], 2, "may have loaded the change. Run `export`"),
    ],
)
def test_a_reload_that_fails_changes_neither_the_file_nor_the_database(
    file, store, config, assets, answers, reloads, message
):
    fill(store, config, ACME, STUDIO)
    config.tenants_file.write_bytes(before := b"# By hand\n" + config.tenants_file.read_bytes())
    assets.answers = answers
    with pytest.raises(RuntimeError, match=message):
        file.make(tenants.switch("acme", PUBLISH, False))
    assert config.tenants_file.read_bytes() == before
    assert store.tenants() == [ACME, STUDIO]
    assert len(assets.loaded) == reloads
    assert assets.loaded[0] != before and assets.loaded[1:] in ([], [before])


def test_the_first_tenant_of_all_makes_the_file(file, store, config, assets):
    change = tenants.add("acme", now=NOW, emails=["team@acme.example"])
    assets.answers = [409]
    with pytest.raises(RuntimeError, match="refused the change"):
        file.make(change)
    assert (store.tenants(), config.tenants_file.exists()) == ([], False)
    file.make(change)
    assert config.tenants_file.read_bytes() == render(exported(store.tenants()))


def test_a_change_that_the_file_says_nothing_about_leaves_it_alone(file, store, config, assets):
    content = b"# By hand\n" + fill(store, config, ACME, SOLO)
    config.tenants_file.write_bytes(content)
    file.make(tenants.add_user("acme", "max@acme.example", now=NOW, name="Max Acme"))
    file.make(tenants.switch("solo", PUBLISH, True))
    assert store.tenant("acme").users[1].name == "Max Acme"
    assert store.tenant("solo").publish
    assert (config.tenants_file.read_bytes(), assets.loaded) == (content, [])


def test_a_database_that_fails_in_the_end_takes_the_change_back(
    file, store, config, assets, monkeypatch
):
    before = fill(store, config, ACME)
    switch, calls = store.switch, []

    def fails_the_second_time(*arguments):
        calls.append(arguments)
        if len(calls) == 2:
            raise sqlite3.OperationalError("database or disk is full")
        switch(*arguments)

    monkeypatch.setattr(store, "switch", fails_the_second_time)
    with pytest.raises(RuntimeError, match="^database or disk is full. Nothing was changed.$"):
        file.make(tenants.switch("acme", PUBLISH, False))
    assert (store.tenants(), config.tenants_file.read_bytes()) == ([ACME], before)
    assert assets.loaded[-1] == before


def test_a_file_that_was_changed_by_hand_stops_every_change(file, store, config, assets):
    content = fill(store, config, ACME).replace(b"publish = true\n", b"")
    config.tenants_file.write_bytes(content)
    for attempt in (file.make, file.preview):
        with pytest.raises(RuntimeError, match="`check` shows the differences, `export` writes"):
            attempt(tenants.switch("acme", PUBLISH, False))
    assert (config.tenants_file.read_bytes(), assets.loaded) == (content, [])
    assert store.tenants() == [ACME]


def test_nothing_is_written_from_an_empty_database(file, store, config, assets):
    content = render(exported(SAMPLES))
    config.tenants_file.write_bytes(content)
    with pytest.raises(RuntimeError, match="has no tenants yet, .* Take them over with `import`"):
        file.make(tenants.add("fresh", now=NOW))
    for attempt in (file.export, file.preview_export):
        with pytest.raises(RuntimeError, match="The database has no tenants"):
            attempt()
    assert (config.tenants_file.read_bytes(), assets.loaded) == (content, [])


def test_the_last_tenant_stays(file, store, config, assets):
    fill(store, config, ACME)
    with pytest.raises(RuntimeError, match="No tenant would be left"):
        file.make(tenants.remove("acme"))
    assert (store.tenants(), assets.loaded) == ([ACME], [])


def test_only_one_change_goes_on_at_a_time(file, store, config, assets):
    fill(store, config, ACME)
    with (config.data_dir / LOCK_FILE).open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        with pytest.raises(RuntimeError, match="Another change of the tenants is under way"):
            file.make(tenants.switch("acme", PUBLISH, False))
    file.make(tenants.switch("acme", PUBLISH, False))
    assert store.tenants() == [replace(ACME, publish=False)]


def test_a_preview_shows_the_tables_that_change_and_changes_nothing(file, store, config, assets):
    before = fill(store, config, ACME, STUDIO)
    preview = file.preview(tenants.switch("acme", PUBLISH, False))
    assert (preview.changes, preview.reformats) == (True, False)
    assert "- publish = true" in preview.tables.splitlines()
    assert "  [tenants.acme]" in preview.tables.splitlines()
    assert "studio" not in preview.tables
    assert (config.tenants_file.read_bytes(), store.tenants()) == (before, [ACME, STUDIO])
    assert assets.loaded == []


def test_a_preview_tells_when_nothing_changes_or_only_the_database(file, store, config):
    fill(store, config, ACME, SOLO)
    nothing = file.preview(tenants.switch("acme", PUBLISH, True))
    assert (nothing.changes, nothing.tables) == (False, "")
    only_the_database = file.preview(tenants.switch("solo", PUBLISH, True))
    assert (only_the_database.changes, only_the_database.tables) == (True, "")


def test_a_preview_tells_when_the_comments_of_the_file_go(file, store, config, assets):
    config.tenants_file.write_text(BY_HAND)
    file.take_over(config.tenants_file, NOW, dry_run=False)
    change = tenants.switch("acme", PUBLISH, False)
    assert file.preview(change).reformats
    file.make(change)
    assert not file.preview(tenants.switch("acme", PUBLISH, True)).reformats


def test_an_import_fills_the_database_and_leaves_the_file_alone(file, store, config, assets):
    config.tenants_file.write_text(BY_HAND)
    planned = file.take_over(config.tenants_file, NOW, dry_run=True)
    assert store.tenants() == []
    assert file.take_over(config.tenants_file, NOW, dry_run=False) == planned == store.tenants()
    studio, acme = store.tenants()
    assert studio == tenant_of("studio", api=False, api_keys=(), brands=(), default_template=None)
    assert (acme.api, acme.publish, acme.transcribe) == (True, True, False)
    assert [brand.bundle for brand in acme.brands] == ["acme-events", "acme"]
    assert (config.tenants_file.read_text(), assets.loaded) == (BY_HAND, [])
    assert file.differences() == ""


def test_an_import_is_for_an_empty_database_and_a_file_that_exists(file, store, config):
    with pytest.raises(RuntimeError, match="There is no such file."):
        file.take_over(config.tenants_file, NOW, dry_run=False)
    fill(store, config, ACME)
    with pytest.raises(RuntimeError, match="The database has tenants already"):
        file.take_over(config.tenants_file, NOW, dry_run=True)
    assert store.tenants() == [ACME]


def test_the_differences_name_what_each_side_says(file, store, config):
    fill(store, config, ACME, STUDIO)
    assert file.differences() == ""
    text = config.tenants_file.read_text().replace("transcribe = true\n", "")
    config.tenants_file.write_text(text + "\n[tenants.solo]\nemails = []\n")
    lines = file.differences().splitlines()
    assert "+ transcribe = true" in lines and "- [tenants.solo]" in lines
    assert not any("studio" in line for line in lines)


@pytest.mark.parametrize("content", [None, b"[tenants.acme", b"[tenants.other]\n"])
def test_an_export_repairs_the_file(file, store, config, assets, content):
    wanted = fill(store, config, ACME)
    config.tenants_file.unlink()
    if content is not None:
        config.tenants_file.write_bytes(content)
    preview = file.preview_export()
    assert preview.changes and "+ [tenants.acme]" in preview.tables.splitlines()
    file.export()
    assert (config.tenants_file.read_bytes(), assets.loaded) == (wanted, [wanted])
    assert not file.preview_export().changes


def test_an_export_reloads_even_when_the_file_is_right_already(file, store, config, assets):
    wanted = fill(store, config, ACME)
    file.export()
    assert (config.tenants_file.read_bytes(), assets.loaded) == (wanted, [wanted])


def test_an_export_without_a_reload_asks_nobody(file, store, config, assets):
    wanted = fill(store, config, ACME)
    config.tenants_file.unlink()
    file.export(reload=False)
    assert (config.tenants_file.read_bytes(), assets.loaded) == (wanted, [])


def test_a_file_that_cannot_be_written_changes_nothing(file, store, config, assets):
    before = fill(store, config, ACME)
    # Not a folder without the right to write: the tests of CI run as root, who has it anyway.
    config.tenants_file.with_name("tenants.toml.new").mkdir()
    with pytest.raises(RuntimeError, match="cannot be written: Is a directory."):
        file.make(tenants.switch("acme", PUBLISH, False))
    assert (store.tenants(), config.tenants_file.read_bytes()) == ([ACME], before)
    assert assets.loaded == []
