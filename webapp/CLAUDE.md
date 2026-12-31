# CLAUDE.md

## What this is

`contentgun-webapp` is the web app of ContentGun, for customers and for its admin, and the leading
source for the tenants. It runs as the container `webapp` next to `assets`, `mcp`, `publish` and
`transcribe` on the server described in `cg-infra`. So far it has the database and the console: the
login, the admin's view and the customers' view follow. `README.md` has the commands, the settings
and how a change of a tenant works.

It is built like `publish/`, and thin on purpose. One process, one SQLite file with the stdlib
`sqlite3`, no ORM, no queue. What `publish` has solved is taken from there. Everything works on the
console first; the user interface calls the same functions.

## Layout

| Module | Role |
|---|---|
| `app/main.py` | `create_app()` and the lifespan, which opens the store and holds it |
| `app/config.py` | The settings, and `check()` for what the service and the commands cannot work without |
| `app/store.py` | The schema, its migrations, the catalog of plans and every query |
| `app/tenants.py` | What can be done with a tenant: each function checks its input and returns a `Change`, `preview()` shows it, `make()` carries it out |
| `app/tenants_file.py` | The transition: everything that knows the tenants file, see below |
| `app/rules.py` | What a name, an address and a domain look like, copied from `assets` and `mcp` |
| `app/admin.py` | The admin commands |
| `app/routers/` | The routes, so far `/health` |
| `app/errors.py`, `app/logs.py`, `app/request_id.py` | Copied from `publish`, same envelope and log fields |

## When the tenants file goes

The other services are to get the tenants from the database one day. Then these go, and nothing else
should need a change:

- `app/tenants_file.py`, `tests/test_tenants_file.py`, `tests/tenants.export.toml`
- `assets/tests/test_webapp_export.py`
- in `app/admin.py`, the commands `import`, `check` and `export`, and `_is_wanted()` with the
  preview it shows; their tests in `test_admin.py`
- the setting `TENANTS_FILE`
- in `app/tenants.py`, `preview()` goes, and `make()` becomes a plain transaction

So keep what the file looks like, and that there is one at all, out of every other module.

## Things that will bite you

- **A `Change` runs twice.** Once in a trial that is rolled back, to see what the file says after it, and once for good. So it takes the time and the hash of a key from outside; one that asks the clock or makes a key itself would store something else than it has shown and loaded.
- **The database gets a change last.** First the file, then the reload, then the database, so that a reload that fails leaves nothing to undo there. No transaction is open while `contentgun-assets` loads, because that takes seconds and would block every other write.
- **The file has to say what the database says before every change,** compared by its meaning and not as text. That is what catches a file that was edited by hand, a crash between the reload and the commit, and a database that nobody has imported into yet. Never write the file without that check, except in `export`, which is there to settle a difference.
- **What `409` means and what `503` means is not the same.** After a `4xx`, `contentgun-assets` goes on with the tenants it had. After a `5xx`, a timeout or no connection nobody knows, so the old file is loaded once more.
- **The file is replaced, never rewritten in place.** `mcp`, `publish` and `transcribe` read it whenever its stamp changes and would find half a file. The rename needs the right to write into the folder, not into the file. The mode has to be `644`: every container runs as another user.
- **A key that `contentgun-assets` does not know stops it,** at a reload and at its next start. A new key goes into the file only once the deployed `assets` knows it.
- **A locked tenant stays in the file.** `contentgun-assets` does not load while the bucket holds a bundle without its tenant. For the same reason `remove` only works once the bundles are gone.
- **`[tenants.<name>]` starts a line.** `bin/onboard` in `contentgun-templates` looks for it with `grep`.
- **The agreed price is in `subscriptions`, the catalog in `plans`.** A price that changes in the catalog changes for nobody who has the plan. The website names the same prices, limits and modules in `plans.json` and `modules.json`, and both have to change together.
- **The plan sets the modules once, when a tenant is added.** After that they are switched on their own, and `plan` only says where they differ.
- **An API key is shown once and only after the change is stored.** The database has its hash. Never log a key, a hash or an address in full; `mask()` in `app/rules.py` is for the last.
- **One service per database.** `Store.hold()` locks `webapp.lock`. Never `--workers`, never two containers on one volume. The commands run next to the service, and `tenants.lock` lets one change of the tenants through at a time.
- **What is deleted can still be read in the files of the database.** So `remove` ends with `Store.compact()`. A new table with a column `tenant` refers to `tenants` with `ON DELETE CASCADE`; a test looks at every such table.
- **A released migration is never edited,** the prices in the first one included. A change is a new entry in `MIGRATIONS`; `PRAGMA user_version` counts them.
- **`bin/backup` in `cg-infra` reads the copy itself.** It counts `tenants` and `users`. If a migration renames one of them, that script has to change first.
- **`app/rules.py` stays free of other imports.** `assets/tests/test_webapp_rules.py` loads it by its path and compares it with `assets` and `mcp`, because both packages are called `app`.
- **The tests pin their environment and have no network.** `tests/conftest.py` sets the variables before the app is imported and blocks both transports of httpx, the synchronous one of the reload included. The fixture `assets` answers in place of `contentgun-assets` and keeps what the file said at every reload.

## Conventions

The conventions all services share are in the `CLAUDE.md` of `cg-core`. Here also:

- The user interface and the mails will be German, with Du and without dashes. The console is English.
- SQL stays portable, so that a move to Postgres is no rewrite: nothing that only SQLite has, besides the pragmas, `BEGIN IMMEDIATE`, the backup and `compact()`.
- Times are Unix seconds, days are `YYYY-MM-DD`, money is an integer in cents.
- A setting goes into `README.md`, `.env.example` and `webapp.env.example` of `cg-infra`, a command into `README.md`.
