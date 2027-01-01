import hashlib
import io
import os
import re
import time
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest

from app import admin, previews, tenants
from app.store import MONTH, YEAR, Brand, Subscription
from tests.conftest import (
    ACME,
    NOW,
    REFUSAL,
    SAMPLES,
    SOLO,
    STUDIO,
    fill,
    key_hash,
    settings_for,
)

KEY = re.compile(r"^    ([0-9a-f]{64})$", re.MULTILINE)
QUESTION = re.compile(r"[^\n]*\[Y/n\]: ")


@pytest.fixture
def run(config, assets, capsys, monkeypatch):
    def command(*argv, stdin=""):
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        code = admin.main(argv, config)
        output = capsys.readouterr()
        return code, output.out, output.err

    return command


@pytest.fixture
def paying(run, filled, stripe, monkeypatch):
    """Stripe is on, and acme has entered how it pays. Its free months have not begun."""
    monkeypatch.setattr(admin, "time", SimpleNamespace(time=lambda: NOW))
    run("checkout", "acme")
    stripe.pay()
    run("payments", "acme")
    return stripe


def hash_of(out):
    return key_hash(KEY.search(out).group(1))


def today():
    return tenants.local_day(time.time())


def test_list_shows_a_line_for_each_tenant(run, filled):
    assert run("list") == (
        0,
        "acme: Acme GmbH; corporate, 99.00 € a month; owner team@acme.example; active\n"
        "studio: no company; no plan; owner team@studio.example; no bundle\n"
        "solo: no company; no plan; owner team@solo.example; locked\n",
        "",
    )


def test_list_says_when_there_is_no_tenant(run):
    code, out, _ = run("list")
    assert code == 0 and "There are no tenants yet. `import` takes over" in out


def test_show_has_all_that_is_stored(run, filled):
    code, out, _ = run("show", "acme")
    assert code == 0
    assert out.splitlines() == [
        "acme",
        "  Status: active",
        "  Company: Acme GmbH",
        "  Added: 2026-12-24",
        "  Plan: corporate, 99.00 € a month, from 2027-01-01, 2 months free",
        "  Modules: publish, transcribe, api",
        "  Bundles: acme, acme-events Events",
        "  Default template: acme/card",
        "  User: team@acme.example Ada Acme",
        "  User: max@acme.example",
        "  Domain: acme.example",
        "  Domain: events.acme.example",
        "  API keys: 1",
        "  Billing address: Acme GmbH, Main Street 1, 12345 Town, DE, ap@acme.example",
    ]
    _, out, _ = run("show", "studio")
    assert "  Bundles: every one, the built-in demo included" in out
    assert "  API keys: 1, of no use while the API is off" in out and "  Plan: none" in out
    assert ACME.api_keys[0] not in out
    assert run("show", "nobody")[::2] == (
        1,
        "admin: No tenant is called 'nobody'. Known are acme, studio, solo.\n",
    )


def test_add_asks_and_shows_the_key_once(run, store, config):
    code, out, err = run("add", "acme", "Team@Acme.example", stdin="\n")
    assert (code, err) == (0, "")
    acme = store.tenant("acme")
    assert (acme.modules, acme.subscription) == ({"api"}, None)
    assert acme.api_keys == (hash_of(out),)
    assert "+ [tenants.acme]" in out and "Add the tenant acme and reload? [Y/n]: " in out
    assert "bin/tenant restrict acme <bundle>" in out
    assert '[tenants.acme]\napi_keys = ["sha256:' in config.tenants_file.read_text()


def test_add_with_a_plan_takes_the_modules_and_the_price_of_the_catalog(run, store):
    code, out, _ = run(
        *("add", "acme", "team@acme.example", "max@acme.example", "--company", "Acme GmbH"),
        *("--owner-name", "Ada Acme", "--plan", "corporate", "--yes"),
    )
    assert code == 0 and not QUESTION.search(out)
    acme = store.tenant("acme")
    assert (acme.company, acme.modules) == ("Acme GmbH", {"publish", "transcribe", "api"})
    assert [user.name for user in acme.users] == ["Ada Acme", ""]
    assert acme.subscription == Subscription("corporate", MONTH, 14900, today(), 0, None)


def test_add_with_a_plan_without_an_api_makes_no_key(run, store):
    code, out, _ = run(
        *("add", "solo", "kim@solo.example", "--plan", "creative", "--period", "year"),
        *("--price", "249,50", "--start", "2027-02-01", "--free-months", "1", "--yes"),
    )
    assert code == 0 and not KEY.search(out)
    assert "The plan creative has no API, so there is no API key." in out
    solo = store.tenant("solo")
    assert (solo.modules, solo.api_keys) == ({"publish"}, ())
    assert solo.subscription == Subscription("creative", YEAR, 24950, "2027-02-01", 1, None)


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (("acme",), "The tenant acme exists already."),
        (("Fresh",), "'Fresh' is no valid name"),
        (("fresh", "max@acme.example"), "max@acme.example belongs to the tenant acme already."),
        (("fresh", "--price", "99"), "need a --plan"),
        (("fresh", "--plan", "gold"), "No plan is called 'gold'"),
    ],
)
def test_add_refuses_what_cannot_be_and_changes_nothing(run, filled, assets, argv, message):
    code, out, err = run("add", *argv, "--yes")
    assert (code, out) == (1, "")
    assert err.startswith("admin: ") and message in err
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])


def test_the_key_of_a_tenant_that_was_not_added_is_never_shown(run, store, assets):
    assets.answers = [409]
    code, out, err = run("add", "acme", "team@acme.example", "--yes")
    assert code == 1 and not KEY.search(out)
    assert err == f"admin: contentgun-assets refused the change. {REFUSAL}\n"
    assert store.tenants() == []


@pytest.mark.parametrize("stdin", ["n\n", "maybe\nno\n", ""])
def test_without_a_yes_nothing_changes(run, filled, assets, stdin):
    code, out, err = run("publish", "acme", "off", stdin=stdin)
    assert (code, err) == (0, "") and out.endswith("Nothing was changed.\n")
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])


def test_company_names_the_company(run, filled, assets):
    code, out, _ = run("company", "studio", "Studio Blue ")
    assert (code, out.split(";")[0]) == (0, "studio: Studio Blue")
    assert (filled.tenant("studio").company, assets.loaded) == ("Studio Blue", [])


def test_restrict_takes_the_bundles_and_a_default_template(run, filled):
    code, out, _ = run("restrict", "studio", "blue", "red", "red/quote", stdin="y\n")
    assert code == 0 and out.endswith(
        "studio sees blue, red, with the default template red/quote.\n"
    )
    studio = filled.tenant("studio")
    assert (studio.brands, studio.default_template) == ((Brand("blue"), Brand("red")), "red/quote")
    assert run("restrict", "studio", "red", "blue", "red/quote")[1] != "Nothing to change.\n"
    assert run("restrict", "acme", "acme", "acme-events") == (0, "Nothing to change.\n", "")
    code, _, err = run("restrict", "studio", "red", "red/card", "red/quote")
    assert code == 1 and "Name one default template" in err


def test_a_domain_comes_and_goes(run, filled):
    code, out, _ = run("domain", "studio", "studio.example", stdin="y\n")
    assert code == 0 and "Every address of studio.example may sign in for studio" in out
    assert filled.tenant("studio").domains == ("studio.example",)
    code, out, _ = run("domain", "studio", "studio.example", "--remove", "--yes")
    assert code == 0 and "is no domain of studio any more" in out
    assert filled.tenant("studio").domains == ()


def test_a_user_comes_gets_a_name_and_goes(run, filled, assets):
    code, out, _ = run("user", "acme", "kim@acme.example", stdin="y\n")
    assert code == 0 and out.endswith("kim@acme.example is a user of acme.\n")
    assert len(assets.loaded) == 1
    code, out, _ = run("user", "acme", "kim@acme.example", "--name", "Kim Acme")
    assert (code, out) == (0, "kim@acme.example is a user of acme.\n")
    assert len(assets.loaded) == 1
    assert filled.tenant("acme").users[2].name == "Kim Acme"
    code, out, _ = run("user", "acme", "kim@acme.example", "--remove", "--yes")
    assert code == 0 and "every address of acme.example may still sign in for acme" in out
    assert filled.tenant("acme").users == ACME.users


def test_a_user_gets_another_address(run, filled, assets):
    new = ("--new-email", "Ada@Acme.example")
    code, out, _ = run("user", "acme", "team@acme.example", *new, stdin="y\n")
    assert code == 0 and "Let Ada@Acme.example sign in for acme in place of team@" in out
    assert out.endswith(
        "Ada@Acme.example is a user of acme in place of team@acme.example.\n"
        "Note: every address of acme.example may still sign in for acme through claude.ai.\n"
    )
    assert len(assets.loaded) == 1
    ada, kim = ACME.users
    assert filled.tenant("acme").users == (replace(ada, email="ada@acme.example"), kim)
    run("user", "acme", "ada@acme.example", *new, "--name", "Ada Miller")
    assert filled.tenant("acme").users[0].name == "Ada Miller"
    assert len(assets.loaded) == 1
    with pytest.raises(SystemExit):
        run("user", "acme", "ada@acme.example", *new, "--remove")


def test_one_user_more_than_the_plan_has_room_for_gets_a_note(run, filled):
    run("plan", "acme", "creative")
    code, out, _ = run("user", "acme", "kim@acme.example", "--yes")
    assert code == 0 and len(filled.tenant("acme").users) == 3
    assert out.endswith("Note: acme has 3 users, and its plan has room for 1.\n")
    for argv in (("acme", "kim@acme.example", "--remove"), ("studio", "kim@studio.example")):
        assert "has room for" not in run("user", *argv, "--yes")[1]


def test_the_modules_are_switched_on_and_off(run, filled):
    code, out, _ = run("transcribe", "studio", "--yes")
    assert code == 0 and out.endswith("Transcription is on for studio.\n")
    code, out, _ = run("publish", "studio", "off", stdin="y\n")
    assert code == 0 and "Scheduled posts will not go out, " in out
    assert out.endswith("Publishing is off for studio.\n")
    assert filled.tenant("studio").modules == {"transcribe"}
    assert run("publish", "studio", "off") == (0, "Nothing to change.\n", "")


def test_the_api_comes_back_with_the_key_it_had(run, filled, config):
    assert STUDIO.api_keys[0] not in config.tenants_file.read_text()
    code, out, _ = run("api", "studio", "on", "--yes")
    assert (code, out.splitlines()[-1]) == (0, "The API is on for studio.")
    assert STUDIO.api_keys[0] in config.tenants_file.read_text()


def test_the_api_of_a_tenant_without_a_key_points_to_the_command_for_one(run, store, config):
    fill(store, config, replace(STUDIO, api_keys=()))
    code, out, _ = run("api", "studio")
    assert (code, out) == (
        0,
        "The API is on for studio.\nstudio has no API key yet: `key studio` makes one.\n",
    )


def test_a_change_of_a_locked_tenant_says_when_it_counts(run, filled, assets):
    code, out, _ = run("publish", "solo")
    assert (code, out) == (
        0,
        "Publishing is on for solo.\n"
        "Note: solo is locked, so this only counts after `unlock solo`.\n",
    )
    assert assets.loaded == []


def test_a_new_key_replaces_the_old_one(run, filled):
    code, out, _ = run("key", "acme", stdin="y\n")
    assert code == 0 and "The API key that acme has stops working." in out
    assert filled.tenant("acme").api_keys == (hash_of(out),) != ACME.api_keys
    code, _, err = run("key", "studio", "--yes")
    assert code == 1 and "The API is off for studio" in err


def test_a_locked_tenant_is_let_in_again_as_it_was(run, filled, config):
    before = config.tenants_file.read_bytes()
    code, out, _ = run("lock", "acme", stdin="y\n")
    assert code == 0 and out.endswith("acme is locked.\n")
    assert "the customer gets a mail about each" in out
    assert b"acme.example" not in config.tenants_file.read_bytes()
    assert run("lock", "acme") == (0, "Nothing to change.\n", "")
    code, out, _ = run("unlock", "acme", "--yes")
    assert code == 0 and out.endswith("acme is unlocked.\n")
    assert (filled.tenants(), config.tenants_file.read_bytes()) == (list(SAMPLES), before)


def test_a_plan_is_stored_with_what_was_agreed_and_loads_nothing(run, filled, assets):
    code, out, _ = run("plan", "studio", "corporate", "--start", "2027-01-01")
    assert (code, out) == (
        0,
        "The plan of studio is corporate, 149.00 € a month, from 2027-01-01.\n"
        "Note: transcribe is off for studio, unlike in the plan. `transcribe studio on` changes "
        "that.\n"
        "Note: api is off for studio, unlike in the plan. `api studio on` changes that.\n",
    )
    code, out, _ = run("plan", "studio", "corporate", "--price", "99", "--end", "2027-12-31")
    assert out.startswith(
        "The plan of studio is corporate, 99.00 € a month, from 2027-01-01, until 2027-12-31.\n"
    )
    code, out, _ = run("plan", "studio", "creative")
    assert (code, out) == (0, f"The plan of studio is creative, 29.00 € a month, from {today()}.\n")
    assert assets.loaded == []


def test_the_billing_address_is_shown_and_changed(run, filled, assets):
    assert run("billing", "studio") == (0, "studio has no billing address yet.\n", "")
    code, out, _ = run("billing", "studio", "--company", "Studio Blue", "--vat-id", "DE123")
    assert code == 0 and "vat id: DE123\n" in out
    code, out, _ = run("billing", "studio", "--vat-id", "", "--city", "Town")
    assert "company: Studio Blue\n" in out and "vat id: \n" in out
    assert out.endswith(f"changed: {today()} by console\n")
    assert run("billing", "studio")[1] == out
    assert assets.loaded == []


def test_checkout_shows_what_is_paid_who_gets_the_invoices_and_the_link(
    run, filled, stripe, monkeypatch
):
    monkeypatch.setattr(admin, "time", SimpleNamespace(time=lambda: NOW))
    code, out, _ = run("checkout", "acme")
    (link,) = stripe.links.values()
    assert (code, out) == (
        0,
        "acme pays for corporate, 99.00 € a month, from 2027-01-01, 2 months free.\n"
        "The invoices go to Acme GmbH, Main Street 1, 12345 Town, DE, ap@acme.example.\n"
        f"The link works once and until 2026-12-25 09:13:\n\n    {link['url']}\n\n",
    )
    nothing_to_pay = "admin: studio has no plan, so there is nothing to pay.\n"
    assert run("checkout", "studio") == (1, "", nothing_to_pay)


def test_the_payments_of_the_tenants_are_shown(run, paying):
    assert run("payments") == (0, "acme: first charge on 2027-03-01\n", "")
    assert run("payments", "studio") == (0, "studio: no payment method yet\n", "")
    _, out, _ = run("list")
    assert out.splitlines()[:2] == [
        "acme: Acme GmbH; corporate, 99.00 € a month; first charge on 2027-03-01; "
        "owner team@acme.example; active",
        "studio: no company; no plan; owner team@studio.example; no bundle",
    ]
    assert "\n  Payment: first charge on 2027-03-01\n" in run("show", "acme")[1]
    assert "Payment" not in run("show", "studio")[1]


def test_a_plan_and_an_address_go_to_stripe_first(run, filled, paying):
    assert run("plan", "acme", "corporate", "--price", "129", "--free-months", "3") == (
        0,
        "The plan of acme is corporate, 129.00 € a month, from 2027-01-01, 3 months free.\n"
        "Payment of acme: first charge on 2027-04-01.\n",
        "",
    )
    assert run("billing", "acme", "--zip", "54321")[0] == 0
    (customer,) = paying.customers.values()
    assert customer["address"]["postal_code"] == "54321"
    before = filled.tenants()
    paying.instead["POST"] = (400, {"message": "No."})
    for argv in (("plan", "acme", "creative"), ("billing", "acme", "--zip", "12345")):
        assert run(*argv) == (1, "", "admin: Stripe says: No.\n")
    assert filled.tenants() == before


def test_without_stripe_the_commands_for_it_say_so(run, filled):
    for command in ("checkout", "payments"):
        code, _, err = run(command, "acme")
        assert (code, err) == (1, "admin: Stripe is off, because STRIPE_SECRET_KEY is not set.\n")


def test_the_catalog_is_shown_and_its_prices_change(run, filled):
    code, out, _ = run("plans")
    assert (code, out) == (
        0,
        "creative: 29.00 € a month, 290.00 € a year; 1 brand, 1 user, 300 renderings a month; "
        "publish\n"
        "corporate: 149.00 € a month, 1490.00 € a year; 3 brands, 5 users, 2000 renderings a "
        "month; publish, transcribe, api\n"
        "agency: 299.00 € a month, 2990.00 € a year; unlimited brands, 10 users, 10000 renderings "
        "a month; publish, transcribe, api\n",
    )
    code, out, _ = run("plans", "corporate", "--month", "159")
    assert code == 0 and "goes on paying what was agreed" in out
    assert "corporate: 159.00 € a month, 1490.00 € a year" in out
    assert filled.tenant("acme").subscription == ACME.subscription
    code, _, err = run("plans", "--month", "159")
    assert code == 1 and "Name the plan" in err


@pytest.mark.parametrize("price", ["free", "-1", "1.5", "1.234,50"])
def test_what_is_no_price_is_refused(run, filled, price):
    with pytest.raises(SystemExit):
        run("plans", "corporate", f"--month={price}")


def test_remove_wants_the_name_typed_in(run, filled, assets, config):
    code, out, err = run("remove", "acme", stdin="studio\n")
    assert code == 1 and "- [tenants.acme]" in out
    assert "That is not its name, so nothing was deleted." in err
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])
    code, out, _ = run("remove", "acme", stdin="acme\n")
    assert code == 0 and out.endswith("Deleted acme.\n")
    assert filled.tenants() == [STUDIO, SOLO]
    assert b"acme" not in config.tenants_file.read_bytes()


def test_remove_ends_what_the_tenant_pays(run, filled, paying):
    paying.instead["DELETE"] = httpx.ConnectError("refused")
    assert run("remove", "acme", "--yes") == (1, "", "admin: Stripe cannot be reached: refused.\n")
    assert filled.tenant("acme").stripe.status == "trialing"
    paying.instead.clear()
    code, out, _ = run("remove", "acme", stdin="acme\n")
    assert "What it pays through Stripe ends at once. Its invoices stay at Stripe.\n" in out
    assert code == 0 and out.endswith("acme pays nothing more.\nDeleted acme.\n")
    assert [one["status"] for one in paying.subscriptions.values()] == ["canceled"]
    assert len(paying.customers) == 1


def test_remove_leaves_nothing_readable_in_the_files_of_the_database(run, filled, config):
    filled.start_session("session", "team@acme.example", 0, 2**40)
    assert run("remove", "acme", "--yes") == (0, "Deleted acme.\n", "")
    for file in config.data_dir.iterdir():
        assert b"team@acme.example" not in file.read_bytes()


def test_remove_deletes_the_pictures_of_the_tenant(run, filled, config):
    folder = config.data_dir / previews.FOLDER
    for name in ("acme", "studio"):
        (folder / name / "bundle" / "revision").mkdir(parents=True)
        (folder / name / "bundle" / "revision" / "card.png").write_bytes(b"picture")
    run("remove", "acme", stdin="studio\n")
    assert (folder / "acme").is_dir()
    run("remove", "acme", "--yes")
    assert [entry.name for entry in folder.iterdir()] == ["studio"]


def test_import_check_and_the_first_change(run, filled, store, config, assets, tmp_path):
    other = settings_for(tmp_path / "new", tenants_file=config.tenants_file)
    assert admin.main(("check",), other) == 1
    assert admin.main(("import", str(config.tenants_file), "--dry-run"), other) == 0
    assert admin.main(("check",), other) == 1
    assert admin.main(("import", str(config.tenants_file)), other) == 0
    assert admin.main(("check",), other) == 0
    assert admin.main(("publish", "acme", "off", "--yes"), other) == 0
    assert run("check")[0] == 1


def test_import_names_the_tenants(run, store, config, capsys):
    config.tenants_file.write_text("[tenants.acme]\nemails = ['team@acme.example']\n")
    line = "acme: no company; no plan; owner team@acme.example; no bundle\n"
    code, out, err = run("import", str(config.tenants_file), "--dry-run")
    assert (code, err) == (0, "")
    assert out == f"{line}1 tenant can be imported as the file has them.\n"
    assert store.tenants() == []
    assert run("import", str(config.tenants_file))[1] == f"{line}Imported 1 tenant.\n"
    assert [tenant.name for tenant in store.tenants()] == ["acme"]


def test_check_shows_what_differs_and_export_ends_it(run, filled, config, assets):
    code, out, _ = run("check")
    assert (code, out) == (
        0,
        f"{config.tenants_file} says what the database says about 3 tenants.\n",
    )
    text = config.tenants_file.read_text()
    config.tenants_file.write_text(text.replace("publish = true\n", "", 1))
    code, out, err = run("check")
    assert code == 1 and "+ publish = true" in out
    assert "`export` writes the file from the database." in err
    code, out, _ = run("export", stdin="n\n")
    assert out.endswith("Nothing was changed.\n") and assets.loaded == []
    code, out, _ = run("export", stdin="y\n")
    assert code == 0 and out.endswith(f"Wrote {config.tenants_file} and reloaded.\n")
    assert config.tenants_file.read_text() == text
    assert run("check")[0] == 0


def test_check_names_a_folder_that_the_webapp_cannot_write_to(run, filled, monkeypatch):
    monkeypatch.setattr(os, "access", lambda path, mode: False)
    code, _, err = run("check")
    assert code == 1 and "The webapp may not write into this folder." in err


def test_export_works_without_contentgun_assets(run, filled, config, assets):
    before = config.tenants_file.read_text()
    config.tenants_file.unlink()
    code, out, _ = run("export", "--no-reload", "--yes")
    assert code == 0 and out.endswith(f"Wrote {config.tenants_file}.\n")
    assert (config.tenants_file.read_text(), assets.loaded) == (before, [])


def test_export_asks_before_it_drops_comments(run, filled, config, assets):
    config.tenants_file.write_text("# By hand\n" + config.tenants_file.read_text())
    code, out, _ = run("export", stdin="n\n")
    assert code == 0 and "without the comments it has now" in out and assets.loaded == []


def test_backup_writes_one_file(run, filled, tmp_path):
    target = tmp_path / "copy.sqlite3"
    assert run("backup", str(target)) == (0, f"Wrote {target}.\n", "")
    assert target.read_bytes().startswith(b"SQLite format 3")


def test_a_missing_setting_is_named(run, config, capsys):
    assert admin.main(("list",), config.model_copy(update={"internal_key": ""})) == 1
    assert capsys.readouterr().err.startswith("admin: INTERNAL_KEY must be set")


def test_an_interrupted_question_ends_quietly(run, filled, monkeypatch, assets):
    def interrupt(question):
        raise KeyboardInterrupt

    monkeypatch.setattr(admin, "_agrees", interrupt)
    assert run("publish", "acme", "off")[::2] == (130, "\n")
    assert (filled.tenants(), assets.loaded) == (list(SAMPLES), [])


def test_the_hash_is_the_one_contentgun_assets_makes():
    assert key_hash("one") == f"sha256:{hashlib.sha256(b'one').hexdigest()}"
