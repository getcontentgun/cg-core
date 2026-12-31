import tomllib
from pathlib import Path

from accounts import Owners, read_tenants_file
from app.tenants import TENANT_KEYS, _read_tenants_file, key_digest

# What contentgun-webapp writes for three tenants, one of them locked. Its own tests pin that it
# does. Both packages are called app, so nothing of it can be imported here.
EXPORT = Path(__file__).resolve().parents[2] / "webapp" / "tests" / "tenants.export.toml"


def test_the_service_reads_what_the_webapp_writes():
    acme, solo, studio = _read_tenants_file(EXPORT)
    assert (acme.name, solo.name, studio.name) == ("acme", "solo", "studio")
    assert acme.key_hashes == (key_digest("acme-key"),)
    assert acme.emails == ("team@acme.example", "max@acme.example")
    assert acme.domains == ("acme.example", "events.acme.example")
    assert acme.transcribe and acme.publish
    assert (acme.bundles, acme.default_template) == ({"acme", "acme-events"}, "acme/card")
    assert (solo.key_hashes, solo.emails, solo.domains) == ((), (), ())
    assert not (solo.transcribe or solo.publish)
    assert (solo.bundles, solo.default_template) == ({"solo"}, "solo/card")
    assert (studio.bundles, studio.default_template) == (None, None)


def test_the_remote_server_reads_what_the_webapp_writes():
    assert read_tenants_file(EXPORT) == Owners(
        addresses={
            "team@acme.example": "acme",
            "max@acme.example": "acme",
            "team@studio.example": "studio",
        },
        domains={"acme.example": "acme", "events.acme.example": "acme"},
    )


def test_the_webapp_writes_every_key_that_the_service_knows():
    tables = tomllib.loads(EXPORT.read_text(encoding="utf-8"))["tenants"].values()
    assert {key for table in tables for key in table} == TENANT_KEYS
