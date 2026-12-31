# contentgun-webapp

The web app of ContentGun at `app.contentgun.de`, and the place where its tenants are kept: who they
are, their addresses, domains and API keys, their bundles and modules, their plan and their billing
address. So far it has no user interface: everything runs on the console, and the service itself
only answers `GET /health`.

It is deliberately thin: one process and one SQLite file. The other services do not ask it for
anything. They read the tenants file, which the webapp writes from its database at every change. That
is a transition, see [The tenants file](#the-tenants-file).

## Running it locally

Needs Python 3.11 or newer.

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
```

In `.env`, `INTERNAL_KEY` is the one of the `contentgun-assets` at `ASSETS_BASE_URL`, `TENANTS_FILE`
the file that it reads, and `ADMIN_EMAILS` your address. Then:

```
bin/development
```

It checks the setup and serves `http://127.0.0.1:8060`. The commands need no running service, but
`contentgun-assets` has to run for a change, because it loads the file. The first tenants come from
a file that is there already:

```
.venv/bin/python -m app.admin import ../assets/tenants.toml
```

## The admin commands

They work while the service runs. In the container they are
`docker compose exec webapp python -m app.admin <command>`; leave out `-T`, or there is nobody to
ask. `--help` after a command shows its options.

| Command | What it does |
|---|---|
| `list` | Shows a line for each tenant: company, plan, price, owner, and whether it is active, locked or without a bundle |
| `show <name>` | Shows all that is stored about a tenant |
| `add <name> [<email>...]` | Adds a tenant with `--company`, `--owner-name` and `--plan`, and shows its API key, this once. The plan decides on the modules. Without one, the tenant gets an API key and no other module |
| `company <name> <company>` | Names the company of a tenant |
| `restrict <name> <bundle>... [<bundle>/<template>]` | Sets the bundles a tenant sees, every one of them, and its default template, by default the card of the first bundle |
| `user <name> <email> [--name <name>]` | Lets an address sign in for a tenant, or names a user who is there; `--remove` takes the address away |
| `domain <name> <domain>` | Lets every address of a mail domain sign in through claude.ai, except the users of other tenants; `--remove` takes the domain away |
| `publish`, `transcribe`, `api` `<name> [on\|off]` | Switches a module, by default on. An API key only counts while `api` is on |
| `key <name>` | Gives a tenant a new API key in place of the one it has, and shows it this once |
| `lock <name>`, `unlock <name>` | Keeps everybody of a tenant out, and lets them in again. Nothing is deleted |
| `plan <name> <plan>` | Stores the plan and what was agreed: `--period`, `--price`, `--start`, `--free-months`, `--end`. What is not given stays as it was while the plan stays the same |
| `billing <name>` | Shows the billing address, or changes the fields that are given, such as `--street` |
| `plans [<plan>]` | Shows the catalog. `--month` and `--year` change a price in it, for new agreements only |
| `remove <name>` | Deletes a tenant with all that is stored here, after it has asked for the name |
| `import <file>` | Fills the empty database from a tenants file; `--dry-run` only tries it |
| `check` | Compares the tenants file with the database, and says whether the file can be written |
| `export` | Writes the tenants file from the database and has it loaded; `--no-reload` only writes it |
| `backup <file>` | Copies the database into one file, which replaces an older copy |

What changes the tenants file shows the change and asks first; `--yes` skips the question. `plan`,
`company`, `billing` and `plans` change nothing that another service knows, so they do not ask.

`remove` is one step of several: `contentgun-assets` refuses it while the bucket holds a bundle of
the tenant. `bin/tenant remove` in `contentgun-templates` runs it at the right time, and "Deleting a
tenant" in `docs/server-setup.md` of `cg-infra` has all steps.

## The tenants file

`contentgun-assets`, its MCP server, `contentgun-publish` and `contentgun-transcribe` get the tenants
from one file, `TENANTS_FILE`. The webapp writes it, and nobody edits it by hand. Once these services
get the tenants from the database, the file goes, and `import`, `check` and `export` with it.

A change goes like this:

1. The file has to say what the database says. If it does not, nothing is changed: `check` shows the
   differences, and `export` settles them in favour of the database.
2. The change is tried in the database and taken back again. That shows what the file says after it.
3. The new file replaces the old one, and `contentgun-assets` loads it with
   `POST /v1/admin/reload`.
4. Only then the change is stored.

If `contentgun-assets` refuses the file, the old one comes back, and its answer is shown word for
word. If it does not answer, the old one is loaded again as well. When even that is not possible, the
command says so: run `export` once `contentgun-assets` answers again.

A locked tenant stays in the file with its bundles only, without keys, addresses, domains and
modules: `contentgun-assets` does not start while the bucket holds a bundle without its tenant.

## Tests

```
bin/test
```

ruff, then pytest. No test reaches the network. `tests/tenants.export.toml` is what the webapp writes
for three tenants, and a test in `assets/tests` loads it with the code that reads it in production.

## Configuration

Settings come from the environment, and locally from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `TENANTS_FILE` | required | The file that the other services read. The webapp replaces it, so it has to be allowed to write into its folder |
| `ASSETS_BASE_URL` | required | Where `contentgun-assets` answers, `http://assets:8010` in production |
| `INTERNAL_KEY` | required | Its `INTERNAL_KEY`, at least 32 characters |
| `ADMIN_EMAILS` | required | Who manages every tenant, separated by commas. Of no use before the login exists, but checked already |
| `DATA_DIR` | `./data` | Where the database lies, on a local disk; `/data` in the image |
| `MAIL` | `smtp` | `console` writes a line to the log in place of every mail. The webapp sends none before the login exists, but checks the settings already |
| `MAIL_FROM` | | Sender of the mails, such as `ContentGun <login@contentgun.de>`. Required with `smtp` |
| `SMTP_HOST` | | Mail server. Required with `smtp`, empty with `console` |
| `SMTP_PORT` | | By default `587` with `starttls` and `465` with `tls` |
| `SMTP_SECURITY` | `starttls` | or `tls`; there is no way to send without encryption |
| `SMTP_USER`, `SMTP_PASSWORD` | | Login at the mail server, both or neither |
| `LOG_FORMAT` | `text` | `json` in production: one JSON object per line on stdout |

A missing or invalid setting stops the start with a sentence that names it.

## Image

```
docker build -t contentgun-webapp .
bin/smoke contentgun-webapp
```

`bin/release` in the root of `cg-core` releases all services with one version, and CI publishes
`ghcr.io/getcontentgun/webapp:X.Y.Z` with the other images; `bin/deploy X.Y.Z` in `cg-infra` deploys
them together.
