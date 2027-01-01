import sqlite3
import stat
from contextlib import closing
from dataclasses import replace

import pytest

from app import store as store_module
from app.store import (
    API,
    DATABASE,
    MIGRATIONS,
    MONTH,
    PUBLISH,
    TRANSCRIBE,
    YEAR,
    Brand,
    Membership,
    Plan,
    Store,
    StripeCustomer,
    Subscription,
    User,
)
from tests.conftest import ACME, NOW, SAMPLES, STUDIO, key_hash, tenant_of

AT_STRIPE = StripeCustomer(
    "cus_1", False, "sub_1", "active", "2027-01-31", "2026-12-31", "No such place.", NOW
)


def tables_of(store):
    """Every table of the database with its columns."""
    with closing(sqlite3.connect(store.path)) as db:
        names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {
            name: [column[1] for column in db.execute(f"PRAGMA table_info({name})")]
            for name in names
        }


def rows_of(store, tenant):
    """How many rows each table that names a tenant has about one."""
    tables = [name for name, columns in tables_of(store).items() if "tenant" in columns]
    with closing(sqlite3.connect(store.path)) as db:
        return {
            table: db.execute(
                f"SELECT COUNT(*) FROM {table} WHERE tenant = ?", (tenant,)
            ).fetchone()[0]
            for table in tables
        }


def test_a_tenant_comes_back_with_all_that_belongs_to_it(store):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    assert store.tenants() == list(SAMPLES)
    assert store.tenant("acme") == ACME


def test_the_tenants_and_what_belongs_to_them_keep_their_order(store):
    for name in ("zebra", "acme"):
        store.add_tenant(tenant_of(name))
    store.add_user("zebra", User("a@zebra.example", "", "owner", NOW))
    assert [tenant.name for tenant in store.tenants()] == ["zebra", "acme"]
    emails = [user.email for user in store.tenant("zebra").users]
    assert emails == ["team@zebra.example", "a@zebra.example"]


def test_the_first_migration_fills_the_catalog(store):
    everything = {"transcribe": True, "publish": True, "api": True}
    only_publish = {"transcribe": False, "publish": True, "api": False}
    assert store.plans() == [
        Plan("creative", "Creative", 2900, 29000, 1, 1, 300, **only_publish),
        Plan("corporate", "Corporate", 14900, 149000, 3, 5, 2000, **everything),
        Plan("agency", "Agency", 29900, 299000, None, 10, 10000, **everything),
    ]
    assert store.plan("creative").modules == {PUBLISH}
    assert store.plan("corporate").modules == {PUBLISH, TRANSCRIBE, API}
    corporate = store.plan("corporate")
    assert (corporate.price_cents(MONTH), corporate.price_cents(YEAR)) == (14900, 149000)


def test_a_price_of_the_catalog_changes_for_nobody_who_has_the_plan(store):
    store.add_tenant(ACME)
    store.add_tenant(replace(STUDIO, subscription=replace(ACME.subscription, price_cents=14900)))
    before = [tenant.subscription for tenant in store.tenants()]
    store.price("corporate", 19900, None)
    assert store.plan("corporate").price_month_cents == 19900
    assert store.plan("corporate").price_year_cents == 149000
    assert [tenant.subscription for tenant in store.tenants()] == before


def test_unknown_names_are_refused_with_those_that_exist(store):
    with pytest.raises(RuntimeError, match="'acme'. The database has none yet"):
        store.tenant("acme")
    store.add_tenant(STUDIO)
    with pytest.raises(RuntimeError, match="No tenant is called 'acme'. Known are studio."):
        store.switch("acme", PUBLISH, True)
    with pytest.raises(RuntimeError, match="'gold'. There are creative, corporate, agency."):
        store.subscribe("studio", Subscription("gold", MONTH, 0, "2027-01-01", 0, None))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"name": "acme"}, "The tenant acme exists already."),
        ({"users": ACME.users}, "team@acme.example belongs to the tenant acme already."),
        ({"domains": ("acme.example",)}, "acme.example belongs to the tenant acme already."),
        ({"api_keys": ACME.api_keys}, "An API key belongs to the tenant acme already."),
    ],
)
def test_what_belongs_to_a_tenant_belongs_to_no_other(store, change, message):
    store.add_tenant(ACME)
    with pytest.raises(RuntimeError, match=message):
        store.add_tenant(replace(tenant_of("studio"), **change))
    assert store.tenants() == [ACME]


def test_adding_what_is_there_already_changes_nothing(store):
    store.add_tenant(ACME)
    store.add_domain("acme", "acme.example")
    store.add_user("acme", User("team@acme.example", "", "owner", NOW + 1))
    assert store.tenant("acme") == ACME


def test_a_user_who_is_there_already_only_gets_the_name(store):
    store.add_tenant(ACME)
    store.add_user("acme", User("max@acme.example", "Max Acme", "owner", NOW + 1))
    assert store.tenant("acme").users[1] == User("max@acme.example", "Max Acme", "owner", NOW)


def test_a_user_with_a_new_address_keeps_the_place_and_the_day(store):
    store.add_tenant(ACME)
    ada, kim = ACME.users
    store.change_user("acme", ada.email, "ada@new.example", None)
    assert store.tenant("acme").users == (replace(ada, email="ada@new.example"), kim)
    store.change_user("acme", "ada@new.example", "ada@new.example", "")
    assert store.tenant("acme").users[0].name == ""
    store.rename_user(kim.email, "Kim Acme")
    assert store.tenant("acme").users[1] == replace(kim, name="Kim Acme")


def test_a_user_only_gets_an_address_that_nobody_has(store):
    store.add_tenant(ACME)
    store.add_tenant(STUDIO)
    for taken in ("max@acme.example", "team@studio.example"):
        with pytest.raises(RuntimeError, match=f"{taken} (is a user of|belongs to)"):
            store.change_user("acme", "team@acme.example", taken, None)
    with pytest.raises(RuntimeError, match="team@studio.example is no user of acme."):
        store.change_user("acme", "team@studio.example", "new@studio.example", None)
    assert store.tenants() == [ACME, STUDIO]


def test_a_user_belongs_to_a_tenant_while_that_is_not_locked(store):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    ada = Membership("acme", "team@acme.example", "Ada Acme", "owner")
    assert store.membership("team@acme.example") == ada
    for stranger in ("team@solo.example", "new@acme.example", ""):
        assert store.membership(stranger) is None
    store.unlock("solo")
    assert store.membership("team@solo.example").tenant == "solo"


def test_removing_a_user_or_a_domain_that_is_not_there_is_refused(store):
    store.add_tenant(ACME)
    store.remove_user("acme", "max@acme.example")
    store.remove_domain("acme", "events.acme.example")
    acme = store.tenant("acme")
    assert (acme.users, acme.domains) == (ACME.users[:1], ("acme.example",))
    with pytest.raises(RuntimeError, match="no user of acme. Every address of acme.example may"):
        store.remove_user("acme", "max@acme.example")
    with pytest.raises(RuntimeError, match="max@other.example is no user of acme.$"):
        store.remove_user("acme", "max@other.example")
    with pytest.raises(RuntimeError, match="events.acme.example is no domain of acme."):
        store.remove_domain("acme", "events.acme.example")


def test_a_restriction_names_every_bundle_and_keeps_the_titles(store):
    store.add_tenant(ACME)
    store.restrict("acme", ("careers", "acme-events"), "careers/card")
    acme = store.tenant("acme")
    assert acme.brands == (Brand("careers"), Brand("acme-events", "Events"))
    assert acme.default_template == "careers/card"


def test_a_new_key_replaces_every_other(store):
    store.add_tenant(replace(ACME, api_keys=(key_hash("one"), key_hash("two"))))
    store.replace_keys("acme", key_hash("three"), NOW)
    assert store.tenant("acme").api_keys == (key_hash("three"),)
    store.switch("acme", API, False)
    with pytest.raises(RuntimeError, match="The API is off for acme"):
        store.replace_keys("acme", key_hash("four"), NOW)


def test_locking_again_keeps_the_time_of_the_first(store):
    store.add_tenant(ACME)
    store.lock("acme", NOW)
    store.lock("acme", NOW + 1)
    assert store.tenant("acme") == replace(ACME, locked_at=NOW)
    store.unlock("acme")
    assert store.tenant("acme") == ACME


def test_what_stripe_says_takes_the_place_of_what_it_said_before(store):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    store.update_stripe("acme", replace(AT_STRIPE, customer="cus_0"))
    store.update_stripe("acme", AT_STRIPE)
    assert store.tenants() == [replace(ACME, stripe=AT_STRIPE), *SAMPLES[1:]]
    assert store.tenant_at_stripe("cus_1") == store.tenant("acme")
    assert [store.tenant_at_stripe(customer) for customer in ("cus_0", "", None)] == [None] * 3


def test_every_table_that_names_a_tenant_loses_its_rows_with_it(store):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    store.update_stripe("acme", AT_STRIPE)
    assert all(rows_of(store, "acme").values())
    others = rows_of(store, "studio")
    store.remove_tenant("acme")
    assert not any(rows_of(store, "acme").values())
    assert rows_of(store, "studio") == others
    assert [tenant.name for tenant in store.tenants()] == ["studio", "solo"]


def test_a_trial_shows_a_change_and_keeps_nothing(store):
    store.add_tenant(ACME)
    with store.trial():
        store.remove_tenant("acme")
        store.add_tenant(STUDIO)
        assert store.tenants() == [STUDIO]
    assert store.tenants() == [ACME]


def test_a_change_that_fails_halfway_leaves_nothing_behind(store):
    with pytest.raises(sqlite3.IntegrityError):
        store.add_tenant(replace(ACME, brands=(Brand("acme"), Brand("acme"))))
    assert store.tenants() == []


def test_what_was_deleted_is_in_no_file_after_compacting(store):
    store.add_tenant(ACME)
    store.add_tenant(STUDIO)
    store.remove_tenant("acme")
    store.compact()
    for file in store.path.parent.iterdir():
        assert b"team@acme.example" not in file.read_bytes()
    assert store.tenants() == [STUDIO]


def test_a_backup_is_a_complete_database_that_only_the_owner_reads(store, tmp_path):
    store.add_tenant(ACME)
    target = tmp_path / "copy.sqlite3"
    target.write_text("an older copy")
    store.backup(target)
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    copy = Store(target)
    assert copy.tenants() == [ACME]
    copy.close()
    with pytest.raises(RuntimeError, match="is the database itself"):
        store.backup(store.path)


def test_the_database_is_readable_for_its_owner_only(store):
    assert store.path.name == DATABASE
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600


def test_only_one_service_holds_the_database(store):
    store.hold()
    second = Store(store.path)
    with pytest.raises(RuntimeError, match="Another service uses this database"):
        second.hold()
    second.close()


def test_a_session_counts_until_it_expires_and_goes_with_the_next_one(store):
    store.start_session("first", "admin@contentgun.example", NOW, NOW + 100)
    assert store.session("first", NOW + 99) == "admin@contentgun.example"
    assert store.session("first", NOW + 100) is None
    assert store.session("other", NOW) is None
    store.start_session("second", "admin@contentgun.example", NOW + 100, NOW + 200)
    assert store.session("first", NOW) is None
    store.end_session("second")
    assert store.session("second", NOW + 100) is None


def test_only_the_sessions_of_admins_and_users_stay(store):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    admins = ("admin@contentgun.example", "other@contentgun.example")
    kept = [*admins, "team@acme.example", "max@acme.example", "team@studio.example"]
    # A user of a locked tenant, and somebody at the domain of one.
    gone = ["team@solo.example", "new@acme.example"]
    for email in kept + gone:
        store.start_session(email, email, NOW, NOW + 100)
    store.end_sessions_of_strangers(admins)
    assert [email for email in kept + gone if store.session(email, NOW)] == kept


@pytest.fixture
def earlier(store, tmp_path, monkeypatch):
    """Makes the database that a release before this one has left, with the rows of the store."""

    def leave(release):
        path = tmp_path / DATABASE
        with monkeypatch.context() as patch:
            patch.setattr(store_module, "MIGRATIONS", MIGRATIONS[:release])
            old = Store(path)
            tables = tables_of(old)
            old.close()
        with closing(sqlite3.connect(path)) as db:
            db.execute("ATTACH ? AS store", (str(store.path),))
            for table in tables:
                db.execute(f"INSERT OR IGNORE INTO main.{table} SELECT * FROM store.{table}")
            db.commit()
        return path

    return leave


@pytest.mark.parametrize("release", range(1, len(MIGRATIONS)))
def test_a_database_of_an_earlier_release_keeps_its_tenants(store, earlier, release):
    for tenant in SAMPLES:
        store.add_tenant(tenant)
    new = Store(earlier(release))
    assert new.tenants() == list(SAMPLES)
    assert tables_of(new) == tables_of(store)
    new.close()


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("", "DE"),
        ("Deutschland", "DE"),
        ("Österreich", "AT"),
        ("Switzerland", "CH"),
        ("de", "DE"),
        ("Atlantis", "Atlantis"),
    ],
)
def test_a_country_from_before_gets_its_two_letters(store, earlier, before, after):
    store.add_tenant(replace(ACME, billing=replace(ACME.billing, country=before)))
    new = Store(earlier(2))
    assert new.tenant("acme").billing.country == after
    new.close()


def test_a_database_of_a_newer_service_is_refused(store, monkeypatch):
    monkeypatch.setattr(store_module, "MIGRATIONS", MIGRATIONS[:-1])
    with pytest.raises(RuntimeError, match="A newer service has used it"):
        Store(store.path)


def test_a_file_that_is_no_database_is_refused(tmp_path):
    path = tmp_path / DATABASE
    path.write_text("no database at all, but long enough to be taken for one")
    with pytest.raises(RuntimeError, match="The database cannot be opened"):
        Store(path)
