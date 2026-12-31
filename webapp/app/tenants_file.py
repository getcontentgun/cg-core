"""The tenants file, which contentgun-assets, its MCP server, contentgun-publish and
contentgun-transcribe read. The webapp writes it from its database at every change, until these
services get the tenants from there themselves. Nothing else in the webapp knows what the file looks
like, so that this module can go then, see CLAUDE.md."""

import difflib
import fcntl
import json
import os
import re
import sqlite3
import tomllib
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import Settings
from app.errors import as_sentence
from app.rules import DOMAIN, NAME, NAME_RULE, normalize
from app.store import OWNER, Brand, Change, Store, Tenant, User

FILE_KEYS = frozenset({"tenants"})
TENANT_KEYS = frozenset(
    {"api_keys", "emails", "domains", "transcribe", "publish", "bundles", "default_template"}
)
KEY_HASH = re.compile(r"sha256:([0-9a-fA-F]{64})")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
HEADER = """\
# contentgun-webapp writes this file from its database. Change the tenants there: a change here is
# not taken over, and it stops the next one made there.
"""
LOCK_FILE = "tenants.lock"
CONNECT_TIMEOUT_S = 10.0
# A reload copies the bundles of every tenant out of the bucket.
RELOAD_TIMEOUT_S = 120.0


class _Refused(RuntimeError):
    """contentgun-assets said no, and goes on with the tenants it had."""


class _Unclear(RuntimeError):
    """It is open which tenants contentgun-assets goes on with."""


@dataclass(frozen=True)
class Entry:
    """A tenant as the file has it."""

    name: str
    api_keys: tuple[str, ...] = ()
    emails: tuple[str, ...] = ()
    domains: tuple[str, ...] = ()
    transcribe: bool = False
    publish: bool = False
    bundles: tuple[str, ...] | None = None
    default_template: str | None = None

    @property
    def meaning(self) -> tuple:
        """What the services make of it: the order of a list means nothing."""
        return (
            frozenset(self.api_keys),
            frozenset(self.emails),
            frozenset(self.domains),
            self.transcribe,
            self.publish,
            None if self.bundles is None else frozenset(self.bundles),
            self.default_template,
        )


@dataclass(frozen=True)
class Preview:
    """What a change does: whether it does anything, the tables of the file that change, and whether
    the file has comments or a layout of its own, which go when it is written."""

    changes: bool
    tables: str
    reformats: bool


def parse(path: Path, content: bytes) -> list[Entry]:
    """The tenants of a file, read as strictly as contentgun-assets does."""
    try:
        raw = tomllib.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise RuntimeError(f"{path}: The tenants file is not valid TOML: {exc}.") from None
    unknown = sorted(set(raw) - FILE_KEYS)
    if unknown:
        raise RuntimeError(f"{path}: The tenants file has the unknown key {unknown[0]!r}.")
    table = raw.get("tenants")
    if not isinstance(table, dict) or not table:
        raise RuntimeError(f"{path}: The tenants file declares no tenant.")
    owners: dict[tuple[str, str], str] = {}
    return [_entry(path, name, entry, owners) for name, entry in table.items()]


def _entry(path: Path, name: str, raw: object, owners: dict[tuple[str, str], str]) -> Entry:
    def invalid(problem: str) -> RuntimeError:
        return RuntimeError(f"{path}: Tenant {name!r} {problem}.")

    def strings(key: str) -> list[str]:
        value = raw.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise invalid(f"must list its {key} as strings")
        return value

    def switch(key: str) -> bool:
        value = raw.get(key, False)
        if not isinstance(value, bool):
            raise invalid(f"must set {key} to true or false")
        return value

    def unique(key: str, what: str, values: list[str]) -> tuple[str, ...]:
        for value in values:
            owner = owners.setdefault((key, value), name)
            if owner != name:
                raise invalid(f"shares {what} with tenant {owner!r}")
        if len(set(values)) < len(values):
            raise invalid(f"lists {what} twice")
        return tuple(values)

    if not NAME.fullmatch(name):
        raise RuntimeError(f"{path}: The tenant name {name!r} must use {NAME_RULE}.")
    if not isinstance(raw, dict):
        raise invalid("must be a table, written as [tenants.<name>]")
    unknown = sorted(set(raw) - TENANT_KEYS)
    if unknown:
        raise invalid(f"has the unknown key {unknown[0]!r}")

    hashes = [KEY_HASH.fullmatch(value.strip()) for value in strings("api_keys")]
    if None in hashes:
        # The value is left out of the message: it may be a key pasted in by mistake.
        raise invalid("has an entry in api_keys that is no hash such as 'sha256:<64 hex digits>'")
    emails = [normalize(value) for value in strings("emails")]
    for email in emails:
        if not EMAIL.fullmatch(email):
            raise invalid(f"has the email address {email!r}, which is not one")
    domains = [normalize(value) for value in strings("domains")]
    if not all(DOMAIN.fullmatch(domain) for domain in domains):
        # The value is left out of the message: it may be a full address in the wrong key.
        raise invalid("has an entry in domains that is no domain name such as 'acme.example'")
    bundles = tuple(dict.fromkeys(strings("bundles"))) if "bundles" in raw else None
    if bundles == ():
        raise invalid("lists no bundle in bundles")
    default = raw.get("default_template")
    if default is not None and (not isinstance(default, str) or not default.strip()):
        raise invalid("has a default_template that is not a template id")
    return Entry(
        name=name,
        api_keys=unique(
            "api_keys", "an API key", [f"sha256:{found.group(1).lower()}" for found in hashes]
        ),
        emails=unique("emails", "an email address", emails),
        domains=unique("domains", "a domain", domains),
        transcribe=switch("transcribe"),
        publish=switch("publish"),
        bundles=bundles,
        default_template=default,
    )


def render(entries: Iterable[Entry]) -> bytes:
    """The content of the file."""
    return "\n".join([HEADER, *(f"{_table(entry)}\n" for entry in entries)]).encode("utf-8")


def _table(entry: Entry) -> str:
    """The table of a tenant. Its header starts a line, because bin/onboard in contentgun-templates
    looks for it there. What json writes for a string, a list or true is TOML as well."""
    values: dict[str, object] = {"api_keys": entry.api_keys, "emails": entry.emails}
    if entry.domains:
        values["domains"] = entry.domains
    values |= {key: True for key in ("transcribe", "publish") if getattr(entry, key)}
    if entry.bundles is not None:
        values["bundles"] = entry.bundles
    if entry.default_template is not None:
        values["default_template"] = entry.default_template
    lines = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items()]
    return "\n".join([f"[tenants.{entry.name}]", *lines])


def exported(tenants: Iterable[Tenant]) -> list[Entry]:
    """What the file says about the tenants. A locked one stays in it with nothing but its bundles:
    contentgun-assets does not load while the bucket holds a bundle without its tenant."""
    entries = []
    for tenant in tenants:
        access = {}
        if tenant.locked_at is None:
            access = {
                "api_keys": tenant.api_keys if tenant.api else (),
                "emails": tuple(user.email for user in tenant.users),
                "domains": tenant.domains,
                "transcribe": tenant.transcribe,
                "publish": tenant.publish,
            }
        bundles = tuple(brand.bundle for brand in tenant.brands) or None
        entries.append(
            Entry(tenant.name, **access, bundles=bundles, default_template=tenant.default_template)
        )
    return entries


def imported(entry: Entry, now: int) -> Tenant:
    """A tenant that exported() turns into the same entry again."""
    return Tenant(
        name=entry.name,
        company="",
        transcribe=entry.transcribe,
        publish=entry.publish,
        api=bool(entry.api_keys),
        default_template=entry.default_template,
        locked_at=None,
        created_at=now,
        brands=tuple(Brand(bundle) for bundle in entry.bundles or ()),
        users=tuple(User(email, "", OWNER, now) for email in entry.emails),
        domains=entry.domains,
        api_keys=entry.api_keys,
    )


def _meaning(entries: Iterable[Entry]) -> dict[str, tuple]:
    return {entry.name: entry.meaning for entry in entries}


def _changed_tables(before: Iterable[Entry], after: Iterable[Entry]) -> str:
    """The tables that mean something else afterwards, with - and + in front of what changes."""
    was = {entry.name: entry for entry in before}
    becomes = {entry.name: entry for entry in after}
    tables = []
    for name in dict.fromkeys([*was, *becomes]):
        old, new = was.get(name), becomes.get(name)
        if old and new and old.meaning == new.meaning:
            continue
        lines = difflib.ndiff(
            _table(old).splitlines() if old else [], _table(new).splitlines() if new else []
        )
        tables.append("\n".join(line for line in lines if not line.startswith("?")))
    return "\n\n".join(tables)


def _has_own_layout(content: bytes | None, entries: Iterable[Entry]) -> bool:
    return content is not None and content != render(entries)


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RuntimeError(f"{path}: The tenants file cannot be read: {exc.strerror}.") from None


def _write(path: Path, content: bytes) -> None:
    """Replaces the file in one step, so that no service reads half of one. Their containers run as
    other users, so everybody may read it."""
    new = path.with_name(f"{path.name}.new")
    try:
        with new.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        new.chmod(0o644)
        os.replace(new, path)
    except OSError as exc:
        with suppress(OSError):
            new.unlink()
        raise RuntimeError(f"{path}: The tenants file cannot be written: {exc.strerror}.") from None


def new_client(config: Settings, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        transport=transport,
        base_url=config.assets_base_url,
        headers={"Authorization": f"Bearer {config.internal_key}"},
        timeout=httpx.Timeout(RELOAD_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
        trust_env=False,
    )


def _said(response: httpx.Response) -> str:
    """What contentgun-assets says about an error, in its own words."""
    try:
        return as_sentence(str(response.json()["error"]))
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}."


class TenantsFile:
    """The file, together with the contentgun-assets that loads it. A change is in the database, in
    the file and loaded, or in none of them."""

    def __init__(self, store: Store, config: Settings):
        self.path = config.tenants_file
        self._store = store
        self._config = config

    def preview(self, change: Change) -> Preview:
        with self._alone():
            content = _read(self.path)
            before = self._agreed(content)
            changes, after = self._tried(change)
        tables = _changed_tables(before, after)
        return Preview(changes, tables, bool(tables) and _has_own_layout(content, before))

    def make(self, change: Change) -> None:
        """Tries a change in the database, and stores it only once contentgun-assets has loaded it.
        The database is not locked in between, because a reload takes seconds."""
        with self._alone():
            content = _read(self.path)
            before = self._agreed(content)
            _, after = self._tried(change)
            written = _meaning(after) != _meaning(before)
            if written:
                self._put(after, instead_of=content)
            try:
                with self._store.transaction():
                    change(self._store)
            except (RuntimeError, sqlite3.Error) as error:
                if not written:
                    raise
                raise RuntimeError(f"{as_sentence(str(error))} {self._undo(content)}") from None

    def take_over(self, path: Path, now: int, *, dry_run: bool) -> list[Tenant]:
        """Fills the empty database with the tenants of a file, and leaves the file as it is."""
        content = _read(path)
        if content is None:
            raise RuntimeError(f"{path}: There is no such file.")
        entries = parse(path, content)
        tenants = [imported(entry, now) for entry in entries]

        def fill(store: Store) -> None:
            for tenant in tenants:
                store.add_tenant(tenant)

        with self._alone():
            if self._store.tenants():
                raise RuntimeError("The database has tenants already, so nothing was imported.")
            _, stored = self._tried(fill)
            if _meaning(stored) != _meaning(entries):
                raise RuntimeError(f"{path}: The database would not keep all that the file says.")
            if not dry_run:
                with self._store.transaction():
                    fill(self._store)
        return tenants

    def differences(self) -> str:
        """The tables on which the file and the database do not agree, with - in front of what only
        the file says and + in front of what only the database says."""
        with self._alone():
            listed = self._listed(_read(self.path))
            return _changed_tables(listed, exported(self._store.tenants()))

    def is_writable(self) -> bool:
        return os.access(self.path.parent, os.W_OK | os.X_OK)

    def preview_export(self) -> Preview:
        with self._alone():
            content = _read(self.path)
            after = self._wanted()
        try:
            before = self._listed(content)
        except RuntimeError:
            # A file that nobody can read any more is one of the reasons for an export.
            before = []
        return Preview(
            content != render(after),
            _changed_tables(before, after),
            _has_own_layout(content, before),
        )

    def export(self, *, reload: bool = True) -> None:
        """Writes the file from the database, whatever it says now, and has it loaded. Without the
        reload this is for a server whose contentgun-assets does not start before it has the
        file."""
        with self._alone():
            after = self._wanted()
            if reload:
                self._put(after, instead_of=_read(self.path))
            else:
                _write(self.path, self._rendered(after))

    @contextmanager
    def _alone(self) -> Iterator[None]:
        """One change at a time, of the service and of the admin commands, from the first look at
        the file until contentgun-assets has answered."""
        with (self._config.data_dir / LOCK_FILE).open("w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError(
                    "Another change of the tenants is under way. Try again once it is done."
                ) from None
            yield

    def _listed(self, content: bytes | None) -> list[Entry]:
        return [] if content is None else parse(self.path, content)

    def _agreed(self, content: bytes | None) -> list[Entry]:
        """The tenants of the file, which have to be those of the database. If they are not,
        somebody has changed the file by hand, or nobody has imported it yet."""
        listed = self._listed(content)
        tenants = self._store.tenants()
        if _meaning(listed) == _meaning(exported(tenants)):
            return listed
        if not tenants:
            raise RuntimeError(
                f"{self.path}: The database has no tenants yet, but the tenants file has. Take "
                "them over with `import` first."
            )
        raise RuntimeError(
            f"{self.path}: The tenants file does not say what the database says, so nothing was "
            "changed. `check` shows the differences, `export` writes the file from the database."
        )

    def _wanted(self) -> list[Entry]:
        entries = exported(self._store.tenants())
        if not entries:
            raise RuntimeError(
                "The database has no tenants, and the tenants file is never written without any."
            )
        return entries

    def _tried(self, change: Change) -> tuple[bool, list[Entry]]:
        """Whether a change does anything, and what the file says after it. Nothing is stored."""
        before = self._store.tenants()
        with self._store.trial():
            change(self._store)
            after = self._store.tenants()
        if not after:
            raise RuntimeError(
                "No tenant would be left, and contentgun-assets does not load without one."
            )
        return after != before, exported(after)

    def _rendered(self, entries: list[Entry]) -> bytes:
        content = render(entries)
        if _meaning(parse(self.path, content)) != _meaning(entries):
            raise RuntimeError(f"{self.path}: The tenants file would not say what it should.")
        return content

    def _put(self, entries: list[Entry], *, instead_of: bytes | None) -> None:
        """Writes the file and has it loaded. If that fails, the file is what it was before."""
        _write(self.path, self._rendered(entries))
        try:
            self._reload()
        except _Refused:
            self._restore(instead_of)
            raise
        except _Unclear as error:
            raise RuntimeError(f"{error} {self._undo(instead_of)}") from None

    def _undo(self, content: bytes | None) -> str:
        """Puts the file back and has it loaded again. Returns how that went."""
        self._restore(content)
        try:
            self._reload()
        except (_Refused, _Unclear):
            return (
                "Nothing was changed, but contentgun-assets may have loaded the change. Run "
                "`export` once it answers again."
            )
        return "Nothing was changed."

    def _restore(self, content: bytes | None) -> None:
        if content is None:
            self.path.unlink(missing_ok=True)
        else:
            _write(self.path, content)

    def _reload(self) -> None:
        try:
            with new_client(self._config) as client:
                response = client.post("/v1/admin/reload")
        except KeyboardInterrupt:
            raise _Unclear("The reload of contentgun-assets was interrupted.") from None
        except httpx.TimeoutException:
            raise _Unclear("contentgun-assets did not answer in time.") from None
        except httpx.HTTPError as exc:
            raise _Unclear(f"contentgun-assets cannot be reached: {exc}.") from None
        if response.status_code == httpx.codes.OK:
            return
        if response.status_code < httpx.codes.INTERNAL_SERVER_ERROR:
            raise _Refused(f"contentgun-assets refused the change. {_said(response)}")
        raise _Unclear(f"contentgun-assets could not reload. {_said(response)}")
