import fcntl
import os
import sqlite3
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal, TextIO

from app.config import Settings
from app.errors import Refusal

DATABASE = "webapp.sqlite3"
SIDE_FILES = ("", "-wal", "-shm")
LOCK_FILE = "webapp.lock"
BUSY_TIMEOUT_S = 10.0

TRANSCRIBE = "transcribe"
PUBLISH = "publish"
API = "api"
# What a plan switches on. Each of them is a column of tenants and of plans.
MODULES = (PUBLISH, TRANSCRIBE, API)

MONTH = "month"
YEAR = "year"
PERIODS = (MONTH, YEAR)

OWNER = "owner"

# One entry per version of the schema. An entry that was released stays as it is; a change is a
# new entry. The ids only keep the order in which the rows came, see _insert().
MIGRATIONS: tuple[tuple[str, ...], ...] = (
    (
        """CREATE TABLE tenants (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            company TEXT NOT NULL,
            transcribe INTEGER NOT NULL,
            publish INTEGER NOT NULL,
            api INTEGER NOT NULL,
            default_template TEXT,
            locked_at BIGINT,
            created_at BIGINT NOT NULL
        )""",
        """CREATE TABLE brands (
            id INTEGER PRIMARY KEY,
            tenant TEXT NOT NULL REFERENCES tenants (name) ON DELETE CASCADE,
            bundle TEXT NOT NULL,
            title TEXT NOT NULL,
            UNIQUE (tenant, bundle)
        )""",
        """CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            tenant TEXT NOT NULL REFERENCES tenants (name) ON DELETE CASCADE,
            email TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at BIGINT NOT NULL
        )""",
        """CREATE TABLE domains (
            id INTEGER PRIMARY KEY,
            tenant TEXT NOT NULL REFERENCES tenants (name) ON DELETE CASCADE,
            domain TEXT NOT NULL UNIQUE
        )""",
        """CREATE TABLE api_keys (
            id INTEGER PRIMARY KEY,
            tenant TEXT NOT NULL REFERENCES tenants (name) ON DELETE CASCADE,
            hash TEXT NOT NULL UNIQUE,
            created_at BIGINT NOT NULL
        )""",
        """CREATE TABLE plans (
            name TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            price_month_cents INTEGER NOT NULL,
            price_year_cents INTEGER NOT NULL,
            brands INTEGER,
            users INTEGER,
            renderings INTEGER,
            transcribe INTEGER NOT NULL,
            publish INTEGER NOT NULL,
            api INTEGER NOT NULL
        )""",
        """CREATE TABLE subscriptions (
            tenant TEXT PRIMARY KEY REFERENCES tenants (name) ON DELETE CASCADE,
            plan TEXT NOT NULL REFERENCES plans (name),
            period TEXT NOT NULL,
            price_cents INTEGER NOT NULL,
            starts_on TEXT NOT NULL,
            free_months INTEGER NOT NULL,
            ends_on TEXT
        )""",
        """CREATE TABLE billing_addresses (
            tenant TEXT PRIMARY KEY REFERENCES tenants (name) ON DELETE CASCADE,
            company TEXT NOT NULL,
            addition TEXT NOT NULL,
            street TEXT NOT NULL,
            zip TEXT NOT NULL,
            city TEXT NOT NULL,
            country TEXT NOT NULL,
            vat_id TEXT NOT NULL,
            email TEXT NOT NULL,
            changed_at BIGINT NOT NULL,
            changed_by TEXT NOT NULL
        )""",
        """INSERT INTO plans (
            name, title, price_month_cents, price_year_cents, brands, users, renderings,
            transcribe, publish, api
        ) VALUES
            ('creative', 'Creative', 2900, 29000, 1, 1, 300, 0, 1, 0),
            ('corporate', 'Corporate', 14900, 149000, 3, 5, 2000, 1, 1, 1),
            ('agency', 'Agency', 29900, 299000, NULL, 10, 10000, 1, 1, 1)""",
    ),
    (
        """CREATE TABLE sessions (
            hash TEXT PRIMARY KEY,
            email TEXT NOT NULL,
            created_at BIGINT NOT NULL,
            expires_at BIGINT NOT NULL
        )""",
    ),
    (
        """CREATE TABLE stripe_customers (
            tenant TEXT PRIMARY KEY REFERENCES tenants (name) ON DELETE CASCADE,
            customer TEXT NOT NULL UNIQUE,
            live INTEGER NOT NULL,
            subscription TEXT,
            status TEXT,
            paid_until TEXT,
            trial_ends_on TEXT,
            invoice_error TEXT,
            asked_at BIGINT NOT NULL
        )""",
        """UPDATE billing_addresses SET country = 'DE'
        WHERE LOWER(country) IN ('', 'de', 'deutschland', 'germany')""",
        """UPDATE billing_addresses SET country = 'AT'
        WHERE LOWER(country) IN ('at', 'Österreich', 'österreich', 'austria')""",
        """UPDATE billing_addresses SET country = 'CH'
        WHERE LOWER(country) IN ('ch', 'schweiz', 'switzerland')""",
    ),
)


@dataclass(frozen=True)
class Brand:
    """A bundle that a tenant sees. Without a title it is shown under the name of the bundle."""

    bundle: str
    title: str = ""


@dataclass(frozen=True)
class User:
    email: str
    name: str
    role: str
    created_at: int


@dataclass(frozen=True)
class Membership:
    """What an address is at the tenant that it belongs to."""

    tenant: str
    email: str
    name: str
    role: str


@dataclass(frozen=True)
class Plan:
    """An entry of the catalog. A limit of None is none."""

    name: str
    title: str
    price_month_cents: int
    price_year_cents: int
    brands: int | None
    users: int | None
    renderings: int | None
    transcribe: bool
    publish: bool
    api: bool

    @property
    def modules(self) -> frozenset[str]:
        return _switched_on(self)

    def price_cents(self, period: str) -> int:
        return self.price_month_cents if period == MONTH else self.price_year_cents


@dataclass(frozen=True)
class Subscription:
    """The plan of a tenant with what was agreed. The days are written YYYY-MM-DD."""

    plan: str
    period: Literal["month", "year"]
    price_cents: int
    starts_on: str
    free_months: int
    ends_on: str | None


@dataclass(frozen=True)
class BillingAddress:
    company: str
    addition: str
    street: str
    zip: str
    city: str
    country: str
    vat_id: str
    email: str
    changed_at: int
    changed_by: str


@dataclass(frozen=True)
class StripeCustomer:
    """The customer that a tenant is at Stripe, with what Stripe has said about its subscription at
    asked_at. status is a word of Stripe, payments.py says what it means. live tells a customer of
    the live mode from one of a sandbox, which the other mode does not know. invoice_error is why
    Stripe cannot issue the last invoice."""

    customer: str
    live: bool
    subscription: str | None
    status: str | None
    paid_until: str | None
    trial_ends_on: str | None
    invoice_error: str | None
    asked_at: int


@dataclass(frozen=True)
class Tenant:
    """A tenant with everything that belongs to it. Without a brand it sees every bundle, the
    built-in demo included. An API key counts only while the module api is on."""

    name: str
    company: str
    transcribe: bool
    publish: bool
    api: bool
    default_template: str | None
    locked_at: int | None
    created_at: int
    brands: tuple[Brand, ...] = ()
    users: tuple[User, ...] = ()
    domains: tuple[str, ...] = ()
    api_keys: tuple[str, ...] = ()
    subscription: Subscription | None = None
    billing: BillingAddress | None = None
    stripe: StripeCustomer | None = None

    @property
    def modules(self) -> frozenset[str]:
        return _switched_on(self)


class Store:
    """The tenants, the catalog of plans and the sessions in one SQLite file. The service and the
    admin commands open it side by side, and every request opens it for itself."""

    def __init__(self, path: Path):
        self.path = path
        self._lock: TextIO | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(mode=0o600)
            # A request goes from thread to thread, but never through two of them at once.
            self._db = sqlite3.connect(
                path, timeout=BUSY_TIMEOUT_S, isolation_level=None, check_same_thread=False
            )
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA journal_mode = WAL")
            # NORMAL may lose the last commits in a power cut, and the tenants file would be ahead
            # of the database.
            self._db.execute("PRAGMA synchronous = FULL")
            self._db.execute("PRAGMA foreign_keys = ON")
            self._migrate()
        except (OSError, sqlite3.Error) as exc:
            raise RuntimeError(f"{path}: The database cannot be opened: {exc}.") from None

    def close(self) -> None:
        self._db.close()
        if self._lock is not None:
            self._lock.close()

    def hold(self) -> None:
        """Makes this the only service on the database, because it is made to run as one process."""
        self._lock = self.path.with_name(LOCK_FILE).open("w")
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                f"{self.path}: Another service uses this database. Run one process only."
            ) from None

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self._db.in_transaction:
            yield
            return
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    @contextmanager
    def trial(self) -> Iterator[None]:
        """A transaction that is never kept, to see what a change does."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        finally:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")

    def _version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self) -> None:
        if self._version() == len(MIGRATIONS):
            return
        with self.transaction():
            # Read again under the lock: an admin command may have migrated in between.
            version = self._version()
            if version > len(MIGRATIONS):
                raise RuntimeError(
                    f"{self.path}: The database has version {version} of the schema, and this "
                    f"service knows {len(MIGRATIONS)}. A newer service has used it."
                )
            for number, statements in enumerate(MIGRATIONS[version:], start=version + 1):
                for statement in statements:
                    self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version = {number}")

    def tenants(self) -> list[Tenant]:
        """Every tenant, in the order they were added."""
        brands = self._by_tenant("brands", lambda row: _row_as(Brand, row))
        users = self._by_tenant("users", lambda row: _row_as(User, row))
        domains = self._by_tenant("domains", lambda row: row["domain"])
        api_keys = self._by_tenant("api_keys", lambda row: row["hash"])
        subscriptions = self._one_each("subscriptions", Subscription)
        billing = self._one_each("billing_addresses", BillingAddress)
        stripe = self._one_each("stripe_customers", StripeCustomer)
        return [
            Tenant(
                name=row["name"],
                company=row["company"],
                transcribe=bool(row["transcribe"]),
                publish=bool(row["publish"]),
                api=bool(row["api"]),
                default_template=row["default_template"],
                locked_at=row["locked_at"],
                created_at=row["created_at"],
                brands=brands.get(row["name"], ()),
                users=users.get(row["name"], ()),
                domains=domains.get(row["name"], ()),
                api_keys=api_keys.get(row["name"], ()),
                subscription=subscriptions.get(row["name"]),
                billing=billing.get(row["name"]),
                stripe=stripe.get(row["name"]),
            )
            for row in self._db.execute("SELECT * FROM tenants ORDER BY id").fetchall()
        ]

    def tenant(self, name: str) -> Tenant:
        tenants = self.tenants()
        for tenant in tenants:
            if tenant.name == name:
                return tenant
        known = ", ".join(tenant.name for tenant in tenants)
        rest = f"Known are {known}." if tenants else "The database has none yet."
        raise Refusal("unknown_tenant", f"No tenant is called {name!r}. {rest}")

    def _by_tenant(self, table: str, make: Callable[[sqlite3.Row], object]) -> dict[str, tuple]:
        """What a table has about each tenant, in the order it came."""
        found = defaultdict(list)
        for row in self._db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall():
            found[row["tenant"]].append(make(row))
        return {tenant: tuple(values) for tenant, values in found.items()}

    def _one_each(self, table: str, kind: type) -> dict[str, object]:
        rows = self._db.execute(f"SELECT * FROM {table}").fetchall()
        return {row["tenant"]: _row_as(kind, row) for row in rows}

    def _insert(self, table: str, **values: object) -> None:
        """Adds a row behind all others. SQLite would number it on its own, other databases would
        not."""
        self._db.execute(
            f"""INSERT INTO {table} (id, {", ".join(values)})
            VALUES ((SELECT COALESCE(MAX(id), 0) + 1 FROM {table}), {", ".join("?" * len(values))})
            """,
            tuple(values.values()),
        )

    def _is_free(self, table: str, column: str, value: str, tenant: str, what: str) -> bool:
        """Whether nobody has a value yet that only one tenant can have. False if this tenant has
        it already."""
        row = self._db.execute(
            f"SELECT tenant FROM {table} WHERE {column} = ?", (value,)
        ).fetchone()
        if row is not None and row["tenant"] != tenant:
            raise Refusal(
                f"{column}_taken",
                f"{what} belongs to the tenant {row['tenant']} already.",
                tenant=row["tenant"],
            )
        return row is None

    def add_tenant(self, tenant: Tenant) -> None:
        """Adds a tenant with everything that belongs to it."""
        with self.transaction():
            if any(known.name == tenant.name for known in self.tenants()):
                raise Refusal("name_taken", f"The tenant {tenant.name} exists already.")
            self._insert(
                "tenants",
                name=tenant.name,
                company=tenant.company,
                transcribe=int(tenant.transcribe),
                publish=int(tenant.publish),
                api=int(tenant.api),
                default_template=tenant.default_template,
                locked_at=tenant.locked_at,
                created_at=tenant.created_at,
            )
            for brand in tenant.brands:
                self._insert("brands", tenant=tenant.name, **asdict(brand))
            for user in tenant.users:
                self.add_user(tenant.name, user)
            for domain in tenant.domains:
                self.add_domain(tenant.name, domain)
            for key_hash in tenant.api_keys:
                self._add_key(tenant.name, key_hash, tenant.created_at)
            if tenant.subscription is not None:
                self.subscribe(tenant.name, tenant.subscription)
            if tenant.billing is not None:
                self.bill(tenant.name, tenant.billing)
            if tenant.stripe is not None:
                self.update_stripe(tenant.name, tenant.stripe)

    def remove_tenant(self, tenant: str) -> None:
        """Deletes a tenant and everything that belongs to it."""
        with self.transaction():
            self.tenant(tenant)
            self._db.execute("DELETE FROM tenants WHERE name = ?", (tenant,))

    def rename_company(self, tenant: str, company: str) -> None:
        with self.transaction():
            self.tenant(tenant)
            self._db.execute("UPDATE tenants SET company = ? WHERE name = ?", (company, tenant))

    def restrict(self, tenant: str, bundles: Sequence[str], default_template: str) -> None:
        """Sets the bundles a tenant sees, every one of them, and its default template. A brand that
        stays keeps its title."""
        with self.transaction():
            titles = {brand.bundle: brand.title for brand in self.tenant(tenant).brands}
            self._db.execute("DELETE FROM brands WHERE tenant = ?", (tenant,))
            for bundle in bundles:
                self._insert("brands", tenant=tenant, bundle=bundle, title=titles.get(bundle, ""))
            self._db.execute(
                "UPDATE tenants SET default_template = ? WHERE name = ?", (default_template, tenant)
            )

    def add_user(self, tenant: str, user: User) -> None:
        """Adds a user. One that the tenant has already only gets the name, if there is one."""
        with self.transaction():
            self.tenant(tenant)
            if self._is_free("users", "email", user.email, tenant, user.email):
                self._insert("users", tenant=tenant, **asdict(user))
            elif user.name:
                self._db.execute(
                    "UPDATE users SET name = ? WHERE email = ?", (user.name, user.email)
                )

    def change_user(self, tenant: str, email: str, new_email: str, name: str | None) -> None:
        """Gives a user another address and another name, None keeps the one they have. The place
        among the others stays."""
        with self.transaction():
            self.tenant(tenant)
            if new_email != email and not self._is_free(
                "users", "email", new_email, tenant, new_email
            ):
                raise Refusal(
                    "email_taken", f"{new_email} is a user of {tenant} already.", tenant=tenant
                )
            changed = self._db.execute(
                """UPDATE users SET email = ?, name = COALESCE(?, name)
                WHERE tenant = ? AND email = ?""",
                (new_email, name, tenant, email),
            )
            if not changed.rowcount:
                raise Refusal("unknown_user", f"{email} is no user of {tenant}.")

    def rename_user(self, email: str, name: str) -> None:
        self._db.execute("UPDATE users SET name = ? WHERE email = ?", (name, email))

    def remove_user(self, tenant: str, email: str) -> None:
        with self.transaction():
            domains = self.tenant(tenant).domains
            deleted = self._db.execute(
                "DELETE FROM users WHERE tenant = ? AND email = ?", (tenant, email)
            )
            if deleted.rowcount:
                return
            domain = email.partition("@")[2]
            hint = f" Every address of {domain} may sign in for it." if domain in domains else ""
            raise Refusal("unknown_user", f"{email} is no user of {tenant}.{hint}")

    def add_domain(self, tenant: str, domain: str) -> None:
        with self.transaction():
            self.tenant(tenant)
            if self._is_free("domains", "domain", domain, tenant, domain):
                self._insert("domains", tenant=tenant, domain=domain)

    def remove_domain(self, tenant: str, domain: str) -> None:
        with self.transaction():
            self.tenant(tenant)
            deleted = self._db.execute(
                "DELETE FROM domains WHERE tenant = ? AND domain = ?", (tenant, domain)
            )
            if not deleted.rowcount:
                raise RuntimeError(f"{domain} is no domain of {tenant}.")

    def switch(self, tenant: str, module: str, on: bool) -> None:
        with self.transaction():
            self.tenant(tenant)
            self._db.execute(f"UPDATE tenants SET {module} = ? WHERE name = ?", (int(on), tenant))

    def replace_keys(self, tenant: str, key_hash: str, now: int) -> None:
        """Gives a tenant one new API key in place of all it had."""
        with self.transaction():
            if not self.tenant(tenant).api:
                raise Refusal(
                    "api_off", f"The API is off for {tenant}, so a key would open nothing."
                )
            self._db.execute("DELETE FROM api_keys WHERE tenant = ?", (tenant,))
            self._add_key(tenant, key_hash, now)

    def _add_key(self, tenant: str, key_hash: str, now: int) -> None:
        if self._is_free("api_keys", "hash", key_hash, tenant, "An API key"):
            self._insert("api_keys", tenant=tenant, hash=key_hash, created_at=now)

    def lock(self, tenant: str, now: int) -> None:
        with self.transaction():
            self.tenant(tenant)
            self._db.execute(
                "UPDATE tenants SET locked_at = COALESCE(locked_at, ?) WHERE name = ?",
                (now, tenant),
            )

    def unlock(self, tenant: str) -> None:
        with self.transaction():
            self.tenant(tenant)
            self._db.execute("UPDATE tenants SET locked_at = NULL WHERE name = ?", (tenant,))

    def plans(self) -> list[Plan]:
        rows = self._db.execute("SELECT * FROM plans ORDER BY price_month_cents, name").fetchall()
        return [_row_as(Plan, row) for row in rows]

    def plan(self, name: str) -> Plan:
        plans = self.plans()
        for plan in plans:
            if plan.name == name:
                return plan
        known = ", ".join(plan.name for plan in plans)
        raise Refusal("invalid_plan", f"No plan is called {name!r}. There are {known}.")

    def price(self, plan: str, month_cents: int | None, year_cents: int | None) -> None:
        """Changes a price in the catalog, None keeps it. Nobody who has the plan pays another price
        for that: theirs is in their subscription."""
        with self.transaction():
            self.plan(plan)
            self._db.execute(
                """UPDATE plans SET
                    price_month_cents = COALESCE(?, price_month_cents),
                    price_year_cents = COALESCE(?, price_year_cents)
                WHERE name = ?""",
                (month_cents, year_cents, plan),
            )

    def subscribe(self, tenant: str, subscription: Subscription) -> None:
        """Stores the plan of a tenant in place of the one it had."""
        self.plan(subscription.plan)
        self._replace("subscriptions", tenant, asdict(subscription))

    def bill(self, tenant: str, billing: BillingAddress) -> None:
        """Stores the billing address of a tenant in place of the one it had."""
        self._replace("billing_addresses", tenant, asdict(billing))

    def update_stripe(self, tenant: str, stripe: StripeCustomer) -> None:
        """Stores what Stripe says about a tenant in place of what it has said before."""
        values = asdict(stripe) | {"live": int(stripe.live)}
        self._replace("stripe_customers", tenant, values)

    def tenant_at_stripe(self, customer: str) -> Tenant | None:
        """The tenant that is this customer at Stripe."""
        row = self._db.execute(
            "SELECT tenant FROM stripe_customers WHERE customer = ?", (customer,)
        ).fetchone()
        return None if row is None else self.tenant(row["tenant"])

    def _replace(self, table: str, tenant: str, values: dict[str, object]) -> None:
        with self.transaction():
            self.tenant(tenant)
            self._db.execute(f"DELETE FROM {table} WHERE tenant = ?", (tenant,))
            self._db.execute(
                f"""INSERT INTO {table} (tenant, {", ".join(values)})
                VALUES (?, {", ".join("?" * len(values))})""",
                (tenant, *values.values()),
            )

    def membership(self, email: str) -> Membership | None:
        """The tenant that an address is a user of. None as well while that one is locked."""
        row = self._db.execute(
            """SELECT users.* FROM users JOIN tenants ON tenants.name = users.tenant
            WHERE users.email = ? AND tenants.locked_at IS NULL""",
            (email,),
        ).fetchone()
        return None if row is None else _row_as(Membership, row)

    def start_session(self, session_hash: str, email: str, now: int, expires_at: int) -> None:
        """Stores a session, and deletes every one that has expired."""
        with self.transaction():
            self._db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            self._db.execute(
                "INSERT INTO sessions (hash, email, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (session_hash, email, now, expires_at),
            )

    def session(self, session_hash: str, now: int) -> str | None:
        """The address that has signed in with a session, as long as it has not expired."""
        row = self._db.execute(
            "SELECT email FROM sessions WHERE hash = ? AND expires_at > ?", (session_hash, now)
        ).fetchone()
        return None if row is None else row["email"]

    def end_session(self, session_hash: str) -> None:
        self._db.execute("DELETE FROM sessions WHERE hash = ?", (session_hash,))

    def end_sessions_of_strangers(self, admins: Sequence[str]) -> None:
        """Deletes the session of everybody who may not sign in any more: neither an admin nor a
        user of a tenant that is not locked."""
        self._db.execute(
            f"""DELETE FROM sessions
            WHERE email NOT IN ({", ".join("?" * len(admins))}) AND email NOT IN (
                SELECT users.email FROM users JOIN tenants ON tenants.name = users.tenant
                WHERE tenants.locked_at IS NULL
            )""",
            tuple(admins),
        )

    def compact(self) -> None:
        """Writes the files of the database anew. Until then, what was deleted can be read in
        them."""
        try:
            self._db.execute("VACUUM")
            busy = self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            if busy:
                raise sqlite3.OperationalError("database is locked")
        except sqlite3.Error as exc:
            raise RuntimeError(
                f"{self.path}: What was deleted can still be read in the files of the database: "
                f"{exc}."
            ) from None

    def backup(self, target: Path) -> None:
        """Copies the database into a file of its own while the service writes to it. An older
        copy is replaced only once the new one is complete."""
        live = {self.path.with_name(f"{self.path.name}{suffix}").resolve() for suffix in SIDE_FILES}
        if target.resolve() in live:
            raise RuntimeError(f"{target} is the database itself. Name another file.")
        try:
            with tempfile.TemporaryDirectory(dir=target.parent, prefix=".backup-") as folder:
                copy = Path(folder) / DATABASE
                self._db.execute("VACUUM INTO ?", (str(copy),))
                copy.chmod(0o600)
                os.replace(copy, target)
        except (OSError, sqlite3.Error) as exc:
            raise RuntimeError(f"{target}: The backup cannot be written: {exc}.") from None


# Something to do with a tenant, see tenants.py. It runs twice, in a trial and for good, so it takes
# every time and every key that it stores from outside.
Change = Callable[[Store], None]


def _switched_on(of: Tenant | Plan) -> frozenset[str]:
    return frozenset(module for module in MODULES if getattr(of, module))


def _row_as(kind: type, row: sqlite3.Row):
    return kind(
        **{
            field.name: bool(row[field.name]) if field.type is bool else row[field.name]
            for field in fields(kind)
        }
    )


def open_store(config: Settings) -> Store:
    return Store(config.data_dir / DATABASE)
