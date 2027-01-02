# CLAUDE.md

## What this is

`contentgun-webapp` is the web app of ContentGun, for customers and for its admin, and the leading
source for the tenants. It runs as the container `webapp` next to `assets`, `mcp`, `publish` and
`transcribe` on the server described in `cg-infra`. `README.md` has the commands, the settings, what
customers see, how the tenants pay, what that needs at Stripe and how a change of a tenant works.

It is built like `publish/`, and thin on purpose. One process, one SQLite file with the stdlib
`sqlite3`, no ORM, no queue, no SDK of Stripe. What `publish` has solved is taken from there.
Everything works on the console first; the user interface calls the same functions.

## Layout

| Module | Role |
|---|---|
| `app/main.py` | `create_app()` with every router, and the lifespan, which opens the store and holds it |
| `app/config.py` | The settings, and `check()` for what the service and the commands cannot work without |
| `app/store.py` | The schema, its migrations, the catalog of plans and every query |
| `app/tenants.py` | What can be done with a tenant: each function checks its input and returns a `Change`, `preview()` shows it, `make()` carries it out |
| `app/tenants_file.py` | The transition: everything that knows the tenants file, see below |
| `app/payments.py` | How the tenants pay: the link, what a change means at Stripe, and the state. Nothing else decides about money |
| `app/stripe.py` | The API of Stripe: a request, what Stripe says about one that it refuses, and the signature of its messages |
| `app/rules.py` | What a name, an address and a domain look like, copied from `assets` and `mcp` |
| `app/countries.py` | The countries of a billing address, and those of the EU |
| `app/admin.py` | The admin commands |
| `app/login.py`, `app/mailer.py` | The sign-ins that have begun, and the mail with the code. Taken from `mcp/`, with the same limits. The mailer also has the mail to the admins about a payment |
| `app/mails.py`, `app/mail_templates/` | Puts a mail together, as text and as HTML. The frame is the same file in `mcp` and `publish` |
| `app/access.py` | The session behind the cookie, what an address may do, and what the routes under `/api/` depend on: `Admin`, `Member` or `Owner` |
| `app/routers/` | The routes: `/health`, the sign-in with the own name, the account of an owner, the templates with their pictures, the plans, the tenants, and the payments with the address that Stripe calls |
| `app/assets.py` | What the webapp asks `contentgun-assets` for, and `Catalogs`, which keeps the templates of a tenant for a moment |
| `app/previews.py` | The pictures of the templates: drawn one after the other, kept below `DATA_DIR` |
| `app/preview_requests.py` | The render requests for these pictures, made from the samples of the templates, and the stripes in place of a photo |
| `app/frontend.py` | Serves the built user interface, with its headers |
| `app/typescript.py` | Writes the types of the API for the user interface, run by `bin/types` |
| `app/errors.py` | The error envelope, and `Refusal`: a sentence for the console, a code for the user interface |
| `app/logs.py`, `app/request_id.py` | Copied from `publish`, same log fields |

The user interface, in `frontend/src/`:

| Folder | Role |
|---|---|
| `api/` | `call()` with the types of `schema.ts`, the hooks that load and change something, and the German for what the service refuses |
| `lib/` | How a day, a price and a plan read, what the plans include, and the German for the templates, their prompts and the help |
| `ui/` | The building blocks, such as fields, dialogs and tables. They know no tenant |
| `pages/` | One file for each page, and what several of them share. `customer/` has the pages of a customer that the admin has opened, `settings/` those that customers have of themselves |
| `test/` | The tests. `open()` shows a page and answers its requests, `startClock()` lets a test skip time |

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
`app/assets.py` stays: the user interface asks for the bundles through it.

## Things that will bite you

- **A `Change` runs twice.** Once in a trial that is rolled back, to see what the file says after it, and once for good. So it takes the time and the hash of a key from outside; one that asks the clock or makes a key itself would store something else than it has shown and loaded.
- **The database gets a change last.** First the file, then the reload, then the database, so that a reload that fails leaves nothing to undo there. No transaction is open while `contentgun-assets` loads, because that takes seconds and would block every other write.
- **The file has to say what the database says before every change,** compared by its meaning and not as text. That is what catches a file that was edited by hand, a crash between the reload and the commit, and a database that nobody has imported into yet. Never write the file without that check, except in `export`, which is there to settle a difference.
- **What `409` means and what `503` means is not the same.** After a `4xx`, `contentgun-assets` goes on with the tenants it had. After a `5xx`, a timeout or no connection nobody knows, so the old file is loaded once more.
- **The file is replaced, never rewritten in place.** `mcp`, `publish` and `transcribe` read it whenever its stamp changes and would find half a file. The rename needs the right to write into the folder, not into the file. The mode has to be `644`: every container runs as another user.
- **A key that `contentgun-assets` does not know stops it,** at a reload and at its next start. A new key goes into the file only once the deployed `assets` knows it.
- **A locked tenant stays in the file.** `contentgun-assets` does not load while the bucket holds a bundle without its tenant. For the same reason `remove` only works once the bundles are gone.
- **`[tenants.<name>]` starts a line.** `bin/onboard` in `cg-infra` looks for it with `grep`.
- **The agreed price is in `subscriptions`, the catalog in `plans`.** A price that changes in the catalog changes for nobody who has the plan. The website names the same prices, limits and modules in `plans.json` and `modules.json`, and both have to change together.
- **The plan sets the modules once, when a tenant is added.** After that they are switched on their own, and `plan` only says where they differ.
- **An API key is shown once and only after the change is stored.** The database has its hash. Never log a key, a hash or an address in full; `mask()` in `app/rules.py` is for the last. No address goes into a path either, because paths end up in logs: a user is removed with `POST …/users/remove`.
- **A session says who somebody is, not what they may do.** `person_of()` is asked again at every request, so nobody keeps an access that was taken away. A route under `/api/` depends on `Admin`, `Member` or `Owner`, or on something that has one of them, such as `Context`; `test_every_route_but_the_login_needs_a_session` goes through all of them, and the tests after it with everybody who may not. No route for customers takes the name of a tenant: it comes from the session.
- **A session goes with the access.** `make()` deletes those of everybody who may not sign in after the change, and the start those of former admins. Without that, an address that is entered again would find its old session open.
- **Whatever Stripe has to know goes through `app/payments.py`.** `subscribe()`, `bill()` and `end()` tell Stripe first and the database last, so a change that Stripe refuses is none. Called past them, `store.subscribe()` and `store.bill()` leave a tenant paying the old price to the old address.
- **`active` does not mean paid.** That is what Stripe calls a subscription while a direct debit is on its way, for days. So `paid_until` comes from the last invoice that is paid.
- **A message of Stripe is a hint.** Messages come twice and in any order. So the route takes only the customer out of one, and `read()` asks Stripe, one at a time behind `payments.lock`. The signature is for the bytes as they came: a coroutine as a dependency reads them, and the route stays a plain `def`.
- **A trial ends at noon in UTC.** Stripe repeats the day of the month in UTC. The midnight that begins March 1 in Germany is February 28 there, and every charge after the first would come on another day.
- **A year after a month is only charged at once with `billing_cycle_anchor`,** and that is `{"type": "now"}`. Without it, Stripe waits until the month is over. During a trial it refuses it.
- **Stripe switches the tax off when it does not know an address any more, and says nothing.** The subscription then has `automatic_tax.enabled` as false, and its invoices go out without tax. `_said()` takes that for an `invoice_problem`, and `bill()` switches it on again.
- **A sandbox and the live account know nothing of each other.** `stripe_customers.live` says where a row comes from, and `_known()` passes over one of the other. Ask for `tenant.stripe` nowhere else.
- **Stripe can have a customer that the database has lost,** to a restore. `metadata.tenant` finds it, or the tenant would pay twice. That search knows a new customer only after some minutes, so the row is stored before the link is made.
- **No number of a customer and no address of a request to Stripe goes into the log.** `app/stripe.py` raises the logger of httpx to WARNING. What Stripe says about a key has the beginning and the end of it, and `_checked()` takes them out.
- **The countries exist twice,** in `app/countries.py` and with their German names in `frontend/src/lib/countries.ts`. A test compares them.
- **Nothing may tell whether an address can sign in,** not the answer and not how long it takes. So the mail goes out after the answer, and a sign-in without a code behaves like any other with a wrong one.
- **A request that changes something has to come from the own pages.** `own_pages_only()` compares `Origin` with `Host`, so Caddy and Vite have to hand on the `Host` that the browser has sent.
- **A route that has a tenant changed is no coroutine.** It takes seconds while `contentgun-assets` loads. FastAPI runs a plain `def` in a thread, and each request opens a connection to the database of its own. The routes of the templates and their pictures are coroutines, because a page with twenty pictures would take up twenty threads. So they never call the database or the disk themselves: a dependency reads the tenant, and `Previews` goes through `asyncio.to_thread`.
- **One picture is drawn at a time.** `contentgun-assets` draws two cards at once and refuses whoever waits for ten seconds, so the other place stays free for what somebody has asked for in a chat. The header `X-Contentgun-Preview` keeps the pictures out of what `bin/usage` in `cg-infra` counts.
- **A picture is kept by the `revision` of its bundle,** and the first one of a new revision deletes what the older ones have left. The address of a picture has the revision in it, so a browser may keep it for a year. If the two differ, it may not, because the bundle has changed since the page was opened.
- **The content security policy lets the page load files of this host and nothing else:** no script and no style inside the HTML, no `data:` address. Only the video of `HELP_VIDEO_URL` may lie elsewhere. That is why `assetsInlineLimit` is 0 in `vite.config.ts`. Vite's own server sends no policy, so what breaks it only shows in a built page.
- **What the service refuses has a code, and its German is in `frontend/src/api/explain.ts`.** Without a sentence there, the English one is shown. A code that is about a value alone starts with `invalid_`.
- **`frontend/src/api/schema.ts` is made by `bin/types`,** and a test fails while it differs from the routes. `app/typescript.py` knows the kinds of types that the routes use so far and stops at any other: teach it the new one.
- **What a plan includes besides its numbers and modules is in `frontend/src/lib/plans.ts`,** because the database does not know it. The website says the same.
- **`contentgun-assets` knows no German name for a template.** `frontend/src/lib/templates.ts` has the names, purposes and prompts by the name of the template, and `card` means the same in every bundle. What is not there is shown in English, from its `template.toml`. `PARTS` there makes the categories of the page and of the menu: a template without German words is a card, and one with `is_video` is under "Videos".
- **Nobody draws the picture of a video template.** `contentgun-assets` cannot render one, so `still_of()` gets the still out of its bundle, and `preview_requests.py` and `Previews` never see it.
- **Node is named twice,** in the first stage of the `Dockerfile` and in the job `test-frontend`; `assets/tests/test_ci.py` compares them. The packages have exact versions and are installed without their scripts.
- **One service per database.** `Store.hold()` locks `webapp.lock`. Never `--workers`, never two containers on one volume. The commands run next to the service, and `tenants.lock` lets one change of the tenants through at a time.
- **What is deleted can still be read in the files of the database.** So `remove` ends with `Store.compact()`. A new table with a column `tenant` refers to `tenants` with `ON DELETE CASCADE`; a test looks at every such table. Sessions belong to an address and not to a tenant, so `make()` deletes them, and `remove` deletes the pictures.
- **A released migration is never edited,** the prices in the first one included. A change is a new entry in `MIGRATIONS`; `PRAGMA user_version` counts them.
- **`bin/backup` in `cg-infra` reads the copy itself.** It counts `tenants` and `users`. If a migration renames one of them, that script has to change first.
- **`app/rules.py` and `app/preview_requests.py` stay free of other imports.** `test_webapp_rules.py` and `test_webapp_previews.py` in `assets/tests` load them by their path, because both packages are called `app`.
- **The tests pin their environment and have no network.** `tests/conftest.py` sets the variables before the app is imported and blocks both transports of httpx, the synchronous one of the reload included. The fixture `assets` answers in place of `contentgun-assets` and keeps what the file said at every reload and which cards it was to draw. The fixture `stripe` does the same for Stripe and switches the payments on. `tests/fake_stripe.py` behaves as a sandbox did on 2027-01-01, which is not always what the reference says, so try out there what it has to learn. The user interface is tested without the service: a request that `open()` has no answer for fails.

## Conventions

The conventions all services share are in the `CLAUDE.md` of `cg-core`. Here also:

- The user interface and the mails are German, with Du and without dashes. The console, the log and the sentence of a `Refusal` are English.
- Colors, fonts and the logo are those of the website. `frontend/src/styles.css` has them as tokens, and no component names a color of its own.
- SQL stays portable, so that a move to Postgres is no rewrite: nothing that only SQLite has, besides the pragmas, `BEGIN IMMEDIATE`, the backup and `compact()`.
- Times are Unix seconds, days are `YYYY-MM-DD`, money is an integer in cents.
- A setting goes into `README.md`, `.env.example` and `webapp.env.example` of `cg-infra`, a command into `README.md`.
