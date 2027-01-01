"""The admin commands: python -m app.admin <command>. They run next to the service, on the same
database and with the same settings."""

import argparse
import re
import sqlite3
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app import payments, previews, tenants
from app.config import Settings, check, settings
from app.errors import as_sentence
from app.store import (
    API,
    MODULES,
    PERIODS,
    PUBLISH,
    TRANSCRIBE,
    BillingAddress,
    Change,
    Plan,
    Store,
    Subscription,
    Tenant,
    open_store,
)
from app.tenants_file import Preview, TenantsFile

EUROS = re.compile(r"([0-9]+)(?:[.,]([0-9]{2}))?")
# Who changed a billing address, when it was nobody who had signed in.
CONSOLE = "console"
TITLES = {PUBLISH: "Publishing", TRANSCRIBE: "Transcription", API: "The API"}
NO_POSTS = "Scheduled posts will not go out, and the customer gets a mail about each."


def _cents(text: str) -> int:
    found = EUROS.fullmatch(text.strip())
    if found is None:
        raise argparse.ArgumentTypeError(f"{text!r} is no price such as 149 or 149.50")
    return int(found.group(1)) * 100 + int(found.group(2) or 0)


def _euros(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02} €"


def _count(number: int, what: str) -> str:
    return f"{number} {what}{'s' * (number != 1)}"


def _price(subscription: Subscription) -> str:
    price = f"{_euros(subscription.price_cents)} a {subscription.period}"
    return f"{subscription.plan}, {price}"


def _agreement(subscription: Subscription) -> str:
    parts = [_price(subscription), f"from {subscription.starts_on}"]
    if subscription.free_months:
        parts.append(f"{_count(subscription.free_months, 'month')} free")
    if subscription.ends_on is not None:
        parts.append(f"until {subscription.ends_on}")
    return ", ".join(parts)


def _address(billing: BillingAddress) -> str:
    town = f"{billing.zip} {billing.city}".strip()
    parts = [billing.company, billing.addition, billing.street, town, billing.country]
    return ", ".join(part for part in [*parts, billing.vat_id, billing.email] if part)


def _payment(tenant: Tenant, config: Settings) -> str | None:
    """How a tenant pays. None if there is nothing to say: Stripe is off, or the tenant has no
    plan."""
    payment = payments.payment_of(tenant, config, tenants.local_day(time.time()))
    if payment is None or (tenant.subscription is None and payment.state == payments.NONE):
        return None
    return payments.sentence_of(payment)


def _line(tenant: Tenant, config: Settings) -> str:
    parts = [
        tenant.company or "no company",
        "no plan" if tenant.subscription is None else _price(tenant.subscription),
        _payment(tenant, config),
        f"owner {tenant.users[0].email}" if tenant.users else "no user",
        tenants.status_of(tenant),
    ]
    return f"{tenant.name}: {'; '.join(part for part in parts if part)}"


def _agrees(question: str) -> bool:
    while True:
        print(f"{question} [Y/n]: ", end="", flush=True)
        line = sys.stdin.readline()
        if not line:
            print()
            return False
        answer = line.strip().lower()
        if answer in ("", "y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def _is_wanted(preview: Preview, question: str, yes: bool, config: Settings) -> bool:
    """Shows what happens to the tenants file, and asks. What leaves it alone needs no question."""
    if not (preview.tables or preview.reformats):
        return True
    if preview.tables:
        print(f"Changes {config.tenants_file}:\n\n{preview.tables}\n")
    if preview.reformats:
        print("Note: the whole file is written anew, without the comments it has now.\n")
    if yes or _agrees(question):
        return True
    print("Nothing was changed.")
    return False


def _make(
    change: Change, question: str, arguments: argparse.Namespace, config: Settings, store: Store
) -> bool:
    """Carries out a change, unless it does nothing or is not wanted after all."""
    preview = tenants.preview(change, store, config)
    if not preview.changes:
        print("Nothing to change.")
        return False
    if not _is_wanted(preview, question, arguments.yes, config):
        return False
    tenants.make(change, store, config)
    return True


def _note_the_lock(name: str, store: Store) -> None:
    if store.tenant(name).locked_at is not None:
        print(f"Note: {name} is locked, so this only counts after `unlock {name}`.")


def overview(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    listed = store.tenants()
    for tenant in listed:
        print(_line(tenant, config))
    if not listed:
        print("There are no tenants yet. `import` takes over those of a tenants file.")


def show(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    tenant = store.tenant(arguments.tenant)
    subscription, billing = tenant.subscription, tenant.billing
    modules = [module for module in MODULES if module in tenant.modules]
    bundles = [f"{brand.bundle} {brand.title}".strip() for brand in tenant.brands]
    payment = _payment(tenant, config)
    keys = str(len(tenant.api_keys) or "none")
    if tenant.api_keys and not tenant.api:
        keys = f"{keys}, of no use while the API is off"
    rows = [
        ("Status", tenants.status_of(tenant)),
        ("Company", tenant.company or "none"),
        ("Added", tenants.local_day(tenant.created_at)),
        ("Plan", "none" if subscription is None else _agreement(subscription)),
        *([] if payment is None else [("Payment", payment)]),
        ("Modules", ", ".join(modules) or "none"),
        ("Bundles", ", ".join(bundles) or "every one, the built-in demo included"),
        ("Default template", tenant.default_template or "the one of contentgun-assets"),
        *(("User", f"{user.email} {user.name}".strip()) for user in tenant.users),
        *(("Domain", domain) for domain in tenant.domains),
        ("API keys", keys),
        ("Billing address", "none" if billing is None else _address(billing)),
    ]
    print(tenant.name)
    for title, value in rows:
        print(f"  {title}: {value}")


def add(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name, now = arguments.tenant, int(time.time())
    plan = None if arguments.plan is None else store.plan(arguments.plan)
    subscription = _agreed(arguments, plan, None, now)
    modules = {API} if plan is None else plan.modules
    key, key_hash = tenants.new_key() if API in modules else (None, None)
    change = tenants.add(
        name,
        now=now,
        company=arguments.company,
        emails=arguments.emails,
        owner_name=arguments.owner_name,
        modules=modules,
        key_hash=key_hash,
        subscription=subscription,
    )
    if not _make(change, f"Add the tenant {name} and reload?", arguments, config, store):
        return
    if key is None:
        print(f"Added {name}. The plan {plan.name} has no API, so there is no API key.")
    else:
        print(f"Added {name}.")
        _show_key(name, key)
    print(
        f"Next, in cg-infra: bin/bundle push {name}, then bin/tenant restrict {name} <bundle>.\n"
        f"Until then {name} sees the built-in demo bundle as well."
    )


def _show_key(name: str, key: str) -> None:
    print(f"The API key of {name}, shown this once:\n\n    {key}\n")


def _agreed(
    arguments: argparse.Namespace, plan: Plan | None, before: Subscription | None, now: int
) -> Subscription | None:
    """The plan with what the options say about it."""
    if plan is None:
        given = (arguments.period, arguments.price, arguments.start, arguments.free_months)
        if any(value is not None for value in given):
            raise RuntimeError("--period, --price, --start and --free-months need a --plan.")
        return None
    return tenants.agreed(
        plan,
        before,
        today=tenants.local_day(now),
        period=arguments.period,
        price_cents=arguments.price,
        starts_on=arguments.start,
        free_months=arguments.free_months,
        ends_on=arguments.end,
    )


def company(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    store.rename_company(arguments.tenant, arguments.company.strip())
    print(_line(store.tenant(arguments.tenant), config))


def restrict(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name = arguments.tenant
    bundles = [value for value in arguments.bundles if "/" not in value]
    templates = [value for value in arguments.bundles if "/" in value]
    if len(templates) > 1:
        raise RuntimeError("Name one default template, not several.")
    change = tenants.restrict(name, bundles, *templates)
    listed = ", ".join(bundles)
    if _make(change, f"Restrict {name} to {listed} and reload?", arguments, config, store):
        default = store.tenant(name).default_template
        print(f"{name} sees {listed}, with the default template {default}.")


def domain(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name = arguments.tenant
    if arguments.remove:
        change = tenants.remove_domain(name, arguments.domain)
        question = f"Take the access of everybody at {arguments.domain} away and reload?"
        done = (
            f"{arguments.domain} is no domain of {name} any more. Only the users of {name} may "
            "still sign in."
        )
    else:
        change = tenants.add_domain(name, arguments.domain)
        question = f"Let every address of {arguments.domain} sign in for {name} and reload?"
        done = (
            f"Every address of {arguments.domain} may sign in for {name} through claude.ai, except "
            "the users of other tenants."
        )
    if _make(change, question, arguments, config, store):
        print(done)
        _note_the_lock(name, store)


def user(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name, email = arguments.tenant, arguments.email
    if arguments.new_email is not None:
        new_email = arguments.new_email
        change = tenants.change_user(name, email, new_email=new_email, name=arguments.name or None)
        question = f"Let {new_email} sign in for {name} in place of {email} and reload?"
        done = f"{new_email} is a user of {name} in place of {email}."
    elif arguments.remove:
        change = tenants.remove_user(name, email)
        question = f"Take the access of {email} to {name} away and reload?"
        done = f"{email} is no user of {name} any more."
    else:
        change = tenants.add_user(name, email, now=int(time.time()), name=arguments.name)
        question = f"Let {email} sign in for {name} and reload?"
        done = f"{email} is a user of {name}."
    if not _make(change, question, arguments, config, store):
        return
    print(done)
    _note_the_lock(name, store)
    tenant = store.tenant(name)
    limit = tenants.user_limit(tenant, store)
    if not arguments.remove and limit is not None and len(tenant.users) > limit:
        print(
            f"Note: {name} has {_count(len(tenant.users), 'user')}, and its plan has room for "
            f"{limit}."
        )
    host = email.strip().lower().partition("@")[2]
    is_gone = arguments.remove or arguments.new_email is not None
    if is_gone and host in tenant.domains:
        print(f"Note: every address of {host} may still sign in for {name} through claude.ai.")


def switch(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name, module, on = arguments.tenant, arguments.module, arguments.state == "on"
    question = f"Switch {module} {arguments.state} for {name} and reload?"
    if module == PUBLISH and not on:
        question = f"{NO_POSTS} {question}"
    change = tenants.switch(name, module, on)
    if not _make(change, question, arguments, config, store):
        return
    print(f"{TITLES[module]} is {arguments.state} for {name}.")
    _note_the_lock(name, store)
    if module == API and on and not store.tenant(name).api_keys:
        print(f"{name} has no API key yet: `key {name}` makes one.")


def key(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name = arguments.tenant
    question = f"Give {name} a new API key and reload?"
    if store.tenant(name).api_keys:
        question = f"The API key that {name} has stops working. {question}"
    new, key_hash = tenants.new_key()
    change = tenants.replace_keys(name, key_hash, now=int(time.time()))
    if _make(change, question, arguments, config, store):
        _show_key(name, new)
        _note_the_lock(name, store)


def lock(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name = arguments.tenant
    question = (
        f"Nobody can sign in for {name} any more, and its API key stops working. {NO_POSTS} All "
        f"that is stored stays. Lock {name} and reload?"
    )
    change = tenants.lock(name, now=int(time.time()))
    if _make(change, question, arguments, config, store):
        print(f"{name} is locked.")


def unlock(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    name = arguments.tenant
    if _make(tenants.unlock(name), f"Unlock {name} and reload?", arguments, config, store):
        print(f"{name} is unlocked.")


def plan(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    tenant, chosen = store.tenant(arguments.tenant), store.plan(arguments.plan)
    now = int(time.time())
    subscription = _agreed(arguments, chosen, tenant.subscription, now)
    payments.subscribe(tenant.name, subscription, store, config, now=now)
    print(f"The plan of {tenant.name} is {_agreement(subscription)}.")
    _print_payment(tenant.name, config, store)
    for module in MODULES:
        if (module in tenant.modules) != (module in chosen.modules):
            wanted, other = ("on", "off") if module in chosen.modules else ("off", "on")
            print(
                f"Note: {module} is {other} for {tenant.name}, unlike in the plan. `{module} "
                f"{tenant.name} {wanted}` changes that."
            )


def _print_payment(name: str, config: Settings, store: Store) -> None:
    payment = _payment(store.tenant(name), config)
    if payment is not None:
        print(f"Payment of {name}: {payment}.")


def checkout(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    tenant = store.tenant(arguments.tenant)
    link = payments.checkout(tenant.name, store, config, now=int(time.time()))
    until = datetime.fromtimestamp(link.expires_at, tenants.LOCAL_ZONE)
    print(f"{tenant.name} pays for {_agreement(tenant.subscription)}.")
    print(f"The invoices go to {_address(tenant.billing)}.")
    print(f"The link works once and until {until:%Y-%m-%d %H:%M}:\n\n    {link.url}\n")


def ask(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    named = arguments.tenant is not None
    listed = [store.tenant(arguments.tenant)] if named else store.tenants()
    for tenant in listed:
        if named or tenant.subscription is not None:
            _, payment = payments.read(tenant.name, store, config, now=int(time.time()))
            print(f"{tenant.name}: {payments.sentence_of(payment)}")


def billing(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    tenant = store.tenant(arguments.tenant)
    given = {field: getattr(arguments, field) for field in tenants.BILLING_FIELDS}
    changes = {field: value for field, value in given.items() if value is not None}
    address = tenant.billing
    if changes:
        address = tenants.billing_address(address, changes, now=int(time.time()), by=CONSOLE)
        payments.bill(tenant.name, address, store, config)
    if address is None:
        print(f"{tenant.name} has no billing address yet.")
        return
    for field in tenants.BILLING_FIELDS:
        print(f"{field.replace('_', ' ')}: {getattr(address, field)}")
    print(f"changed: {tenants.local_day(address.changed_at)} by {address.changed_by}")


def plans(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    changes = (arguments.month, arguments.year)
    if changes != (None, None):
        if arguments.plan is None:
            raise RuntimeError("Name the plan whose price changes.")
        store.price(arguments.plan, *changes)
        print("Who has the plan already goes on paying what was agreed.")
    for listed in store.plans() if arguments.plan is None else [store.plan(arguments.plan)]:
        limits = ", ".join(
            f"unlimited {what}s" if limit is None else _count(limit, what)
            for limit, what in (
                (listed.brands, "brand"),
                (listed.users, "user"),
                (listed.renderings, "rendering"),
            )
        )
        modules = ", ".join(module for module in MODULES if module in listed.modules)
        print(
            f"{listed.name}: {_euros(listed.price_month_cents)} a month, "
            f"{_euros(listed.price_year_cents)} a year; {limits} a month; {modules}"
        )


def remove(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    tenant = store.tenant(arguments.tenant)
    change = tenants.remove(tenant.name)
    preview = tenants.preview(change, store, config)
    if not arguments.yes:
        print(f"This deletes {tenant.name} from {config.tenants_file}:\n\n{preview.tables}\n")
        print("It also deletes the plan, the names and the billing address of the tenant.")
        if config.stripe_secret_key:
            print("What it pays through Stripe ends at once. Its invoices stay at Stripe.")
        print(f"Type {tenant.name} to delete it: ", end="", flush=True)
        if sys.stdin.readline().strip() != tenant.name:
            raise RuntimeError("That is not its name, so nothing was deleted.")
    # Before the tenant goes: nobody would notice that Stripe still charges somebody who has gone.
    if payments.end(tenant.name, store, config):
        print(f"{tenant.name} pays nothing more.")
    tenants.make(change, store, config)
    previews.forget(tenant.name, config)
    print(f"Deleted {tenant.name}.")
    store.compact()


def take_over(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    file = TenantsFile(store, config)
    taken = file.take_over(arguments.file, int(time.time()), dry_run=arguments.dry_run)
    for tenant in taken:
        print(_line(tenant, config))
    if arguments.dry_run:
        print(f"{_count(len(taken), 'tenant')} can be imported as the file has them.")
    else:
        print(f"Imported {_count(len(taken), 'tenant')}.")


def compare(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    file = TenantsFile(store, config)
    listed = store.tenants()
    if not listed:
        raise RuntimeError("The database has no tenants yet. `import` takes over those of a file.")
    differences = file.differences()
    if differences:
        print(f"- is what {file.path} says, + what the database says:\n\n{differences}\n")
        raise RuntimeError("The two differ. `export` writes the file from the database.")
    if not file.is_writable():
        raise RuntimeError(f"{file.path.parent}: The webapp may not write into this folder.")
    print(f"{file.path} says what the database says about {_count(len(listed), 'tenant')}.")


def export(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    file = TenantsFile(store, config)
    preview = file.preview_export()
    question = "Write the file from the database?"
    if not _is_wanted(preview, question, arguments.yes, config):
        return
    file.export(reload=not arguments.no_reload)
    print(f"Wrote {file.path}{'' if arguments.no_reload else ' and reloaded'}.")


def backup(arguments: argparse.Namespace, config: Settings, store: Store) -> None:
    store.backup(arguments.file)
    print(f"Wrote {arguments.file}.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.admin")
    commands = parser.add_subparsers(required=True, metavar="<command>")

    asks = argparse.ArgumentParser(add_help=False)
    asks.add_argument("--yes", action="store_true", help="do not ask")

    conditions = argparse.ArgumentParser(add_help=False)
    conditions.add_argument("--period", choices=PERIODS, help="paid by the month or by the year")
    conditions.add_argument(
        "--price", type=_cents, metavar="<eur>", help="per period, such as 149 or 149.50"
    )
    conditions.add_argument("--start", metavar="<day>", help="the first day, such as 2027-01-31")
    conditions.add_argument("--free-months", type=int, metavar="<n>")

    command = commands.add_parser("list", help="show the tenants")
    command.set_defaults(run=overview)

    command = commands.add_parser("show", help="show all that is stored about a tenant")
    command.add_argument("tenant")
    command.set_defaults(run=show)

    command = commands.add_parser(
        "add", parents=[asks, conditions], help="add a tenant and show its API key once"
    )
    command.description = (
        "The plan decides on the modules, and the price is the one of the catalog, unless --price "
        "names another. Without a plan, the tenant gets an API key and no other module."
    )
    command.add_argument("tenant")
    command.add_argument("emails", nargs="*", metavar="email", help="who may sign in")
    command.add_argument("--company", default="", metavar="<name>")
    command.add_argument("--owner-name", default="", metavar="<name>", help="of the first address")
    command.add_argument("--plan", metavar="<plan>")
    command.set_defaults(run=add, end=None)

    command = commands.add_parser("company", help="name the company of a tenant")
    command.add_argument("tenant")
    command.add_argument("company")
    command.set_defaults(run=company)

    command = commands.add_parser(
        "restrict", parents=[asks], help="set the bundles and the default template of a tenant"
    )
    command.description = (
        "Name every bundle that the tenant sees, and its default template as <bundle>/<template>. "
        "That is the card of the first bundle by default. The bundles have to be in the bucket."
    )
    command.add_argument("tenant")
    command.add_argument("bundles", nargs="+", metavar="bundle")
    command.set_defaults(run=restrict)

    command = commands.add_parser(
        "domain", parents=[asks], help="let every address of a mail domain sign in"
    )
    command.description = (
        "Every address of the domain may sign in for the tenant through claude.ai, except the "
        "users of other tenants. Subdomains do not count."
    )
    command.add_argument("tenant")
    command.add_argument("domain")
    command.add_argument("--remove", action="store_true", help="take the domain away again")
    command.set_defaults(run=domain)

    command = commands.add_parser("user", parents=[asks], help="let an address sign in")
    command.add_argument("tenant")
    command.add_argument("email")
    command.add_argument("--name", default="", metavar="<name>", help="also for one who is there")
    either = command.add_mutually_exclusive_group()
    either.add_argument("--new-email", metavar="<email>", help="takes the place of the address")
    either.add_argument("--remove", action="store_true", help="take the address away again")
    command.set_defaults(run=user)

    for module, title in TITLES.items():
        command = commands.add_parser(
            module, parents=[asks], help=f"switch {title[0].lower()}{title[1:]} on or off"
        )
        command.add_argument("tenant")
        command.add_argument("state", nargs="?", choices=("on", "off"), default="on")
        command.set_defaults(run=switch, module=module)

    command = commands.add_parser(
        "key", parents=[asks], help="give a tenant a new API key in place of the one it has"
    )
    command.add_argument("tenant")
    command.set_defaults(run=key)

    command = commands.add_parser(
        "lock", parents=[asks], help="keep everybody of a tenant out, and delete nothing"
    )
    command.add_argument("tenant")
    command.set_defaults(run=lock)

    command = commands.add_parser("unlock", parents=[asks], help="let a tenant in again")
    command.add_argument("tenant")
    command.set_defaults(run=unlock)

    command = commands.add_parser(
        "plan", parents=[conditions], help="store the plan of a tenant and what was agreed"
    )
    command.description = (
        "What is not given stays as it was, as long as the tenant keeps the plan. A new plan "
        "starts today and has the price of the catalog. The modules stay as they are."
    )
    command.add_argument("tenant")
    command.add_argument("plan")
    command.add_argument("--end", metavar="<day>", help="the last day; an empty one takes it away")
    command.set_defaults(run=plan)

    command = commands.add_parser(
        "checkout", help="make the link on which a tenant enters how to pay"
    )
    command.description = (
        "Stripe then charges what `plan` says and sends the invoices to what `billing` says, so "
        "both have to be there. Another link ends the one before."
    )
    command.add_argument("tenant")
    command.set_defaults(run=checkout)

    command = commands.add_parser("payments", help="ask Stripe how the tenants pay")
    command.description = (
        "Stripe tells every change on its own. This is for the time after an outage, or after the "
        "database was restored, and for a service that Stripe does not reach."
    )
    command.add_argument("tenant", nargs="?")
    command.set_defaults(run=ask)

    command = commands.add_parser("billing", help="show or change the billing address of a tenant")
    command.description = "Changes the fields that are given. An empty one clears the field."
    command.add_argument("tenant")
    for field in tenants.BILLING_FIELDS:
        command.add_argument(f"--{field.replace('_', '-')}", metavar=f"<{field}>")
    command.set_defaults(run=billing)

    command = commands.add_parser("plans", help="show the catalog, or change a price in it")
    command.description = "A new price is for new agreements only, the ones that exist keep theirs."
    command.add_argument("plan", nargs="?")
    command.add_argument("--month", type=_cents, metavar="<eur>", help="the price of a month")
    command.add_argument("--year", type=_cents, metavar="<eur>", help="the price of a year")
    command.set_defaults(run=plans)

    command = commands.add_parser("remove", parents=[asks], help="delete a tenant")
    command.description = (
        "Shows the tenant, asks for its name, and deletes all that is stored here. "
        "contentgun-assets refuses that while the bucket holds a bundle of the tenant, so "
        "bin/tenant remove of cg-infra runs this command at the right time."
    )
    command.add_argument("tenant")
    command.set_defaults(run=remove)

    command = commands.add_parser("import", help="fill the empty database from a tenants file")
    command.add_argument("file", type=Path)
    command.add_argument("--dry-run", action="store_true", help="only see whether it would work")
    command.set_defaults(run=take_over)

    command = commands.add_parser("check", help="compare the tenants file with the database")
    command.set_defaults(run=compare)

    command = commands.add_parser(
        "export", parents=[asks], help="write the tenants file from the database and reload"
    )
    command.description = (
        "Every change of a tenant does that already. This is for the time after the database was "
        "restored, or when `check` finds a difference."
    )
    command.add_argument(
        "--no-reload", action="store_true", help="when contentgun-assets does not run yet"
    )
    command.set_defaults(run=export)

    command = commands.add_parser("backup", help="copy the database while the service runs")
    command.add_argument("file", type=Path)
    command.set_defaults(run=backup)
    return parser


def main(argv: Sequence[str] | None = None, config: Settings = settings) -> int:
    arguments = _parser().parse_args(argv)
    try:
        check(config)
        store = open_store(config)
        try:
            arguments.run(arguments, config, store)
        finally:
            store.close()
    except (RuntimeError, sqlite3.Error) as error:
        print(f"admin: {as_sentence(str(error))}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
