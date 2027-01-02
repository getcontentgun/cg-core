# contentgun-webapp

The web app of ContentGun at `app.contentgun.de`, and the place where its tenants are kept: who they
are, their addresses, domains and API keys, their bundles and modules, their plan and their billing
address. The users of a tenant sign in there and find their templates, each with a picture and the
prompt that makes it, the help, their team, their plan and their billing address. An admin manages
all tenants, and the same works on the console. The tenants pay through Stripe, which gets from here
who pays how much, see [Payments](#payments).

It is deliberately thin: one process, one SQLite file, and a user interface that the process serves
itself. The other services do not ask it for anything. They read the tenants file, which the webapp
writes from its database at every change. That is a transition, see
[The tenants file](#the-tenants-file).

## Running it locally

Needs Python 3.11 or newer, and Node.js 24 or newer for the user interface.

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
npm --prefix frontend ci --ignore-scripts
cp .env.example .env
```

In `.env`, `INTERNAL_KEY` is the one of the `contentgun-assets` at `ASSETS_BASE_URL`, `TENANTS_FILE`
the file that it reads, `ADMIN_EMAILS` your address and `CONTACT_EMAIL` the one that customers write
to. Then:

```
bin/development
```

It checks the setup and serves the web app at `http://127.0.0.1:5173`, and the service behind it at
`http://127.0.0.1:8060`. With `MAIL=console` no mail goes out: the code for a sign-in is in the log.

`contentgun-assets` has to run for a change, because it loads the file, and for the templates with
their pictures. The first tenants come from a file that is there already:

```
.venv/bin/python -m app.admin import ../assets/tenants.toml
```

To work on the user interface alone, `bin/development --live` starts only the frontend, with the data
of `https://app.contentgun.de`; `LIVE_URL` names another web app. It needs neither the virtualenv nor
`.env` nor `contentgun-assets`. The sign-in is the one of the live web app, with a code by mail.
Every other change is refused before it leaves the computer, so nothing there can touch a customer.
What the frontend expects of a new route only shows once the service with it is deployed.

## Signing in

The addresses in `ADMIN_EMAILS` get in, and each of them manages every tenant. The users of a tenant
get in as long as it is not locked, and see their own tenant only. An address can be both. A domain
of a tenant is for claude.ai alone: whoever signs in here has been entered one by one.

1. The address. The answer is the same for every one, so that the page tells nobody who may sign in.
2. The code of six digits that goes to the address by mail. It works once and for 15 minutes, and
   five wrong ones end the sign-in. An address gets three codes in 15 minutes and ten a day.

A session lasts 30 days. Every request checks again whether its address may be there. So a user who
is removed is out at once, everybody of a tenant is while it is locked, and an address that is taken
out of `ADMIN_EMAILS` is out as soon as the service has started again. A restart ends the sign-ins
that have begun, and no session.

## What the users of a tenant see

- **Templates:** the cards, the slides, the thumbnails and the templates for videos of each brand,
  with a picture, the prompt for the chat and what else the template can do. As long as a tenant has
  no bundle of its own, these are the templates of the Default-Bundle.
- **Help:** the setup at claude.ai, examples for the chat, the example carousel of the brand, and an
  example for the API if the module is on. With `HELP_VIDEO_URL` the page begins with a video.
- **Settings:** the own name. An owner also sees the team and the plan, and changes the billing
  address. For another plan or another user there is a mail to `CONTACT_EMAIL`.

An admin sees the templates and the help of a customer too, below its other pages.

All that is known about a template comes from `GET /v1/templates` and `GET /v1/guide` of
`contentgun-assets`, asked for the tenant. What it is called in German, what it is for and how its
prompt begins is in `frontend/src/lib/templates.ts`. A template that is not there is shown with its
own name and description.

The pictures are drawn by `contentgun-assets` from the samples of a template, when somebody looks at
them for the first time, one after the other. They lie in `previews/` below `DATA_DIR`, and nobody
but the users of the tenant and an admin gets them. A template that needs a photo gets stripes in
the color of the brand. When a bundle changes, its old pictures go. To have all of them drawn anew,
delete the folder.

A template that videos are cut with is only shown: ContentGun cuts no video. Its picture is a still
that lies in the bundle, see "Videos" in `assets/docs/bundles/README.md`.

## The user interface

`frontend/` is a React app in TypeScript. The image builds it with Vite, and the service serves the
files. In `frontend`:

| Command | What it does |
|---|---|
| `npm run check` | Runs Biome and the TypeScript compiler |
| `npm run format` | Puts the files into the format that Biome checks |
| `npm test` | Runs Vitest |
| `npm run build` | Builds the files that the service serves, into `dist/` |

It gets everything from the routes under `/api/`, with the cookie of the session. They are made for
the user interface alone and change with it. After a change to one of them, `bin/types` writes their
types into `frontend/src/api/schema.ts`.

The domains of a tenant, the prices in the catalog, `payments` and `remove` are on the console only.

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
| `user <name> <email> [--name <name>]` | Lets an address sign in for a tenant, or names a user who is there; `--new-email` gives them another address, `--remove` takes the address away |
| `domain <name> <domain>` | Lets every address of a mail domain sign in through claude.ai, except the users of other tenants; `--remove` takes the domain away |
| `publish`, `transcribe`, `api` `<name> [on\|off]` | Switches a module, by default on. An API key only counts while `api` is on |
| `key <name>` | Gives a tenant a new API key in place of the one it has, and shows it this once |
| `lock <name>`, `unlock <name>` | Keeps everybody of a tenant out, and lets them in again. Nothing is deleted |
| `plan <name> <plan>` | Stores the plan and what was agreed: `--period`, `--price`, `--start`, `--free-months`, `--end`. What is not given stays as it was while the plan stays the same |
| `billing <name>` | Shows the billing address, or changes the fields that are given, such as `--street`. The country is two letters, such as `DE` |
| `checkout <name>` | Makes the link on which a tenant enters how it pays. The one before stops working |
| `payments [<name>]` | Asks Stripe how the tenants pay, for the time after an outage or after the database was restored |
| `plans [<plan>]` | Shows the catalog. `--month` and `--year` change a price in it, for new agreements only |
| `remove <name>` | Deletes a tenant with all that is stored here, after it has asked for the name. What it pays ends at once |
| `import <file>` | Fills the empty database from a tenants file; `--dry-run` only tries it |
| `check` | Compares the tenants file with the database, and says whether the file can be written |
| `export` | Writes the tenants file from the database and has it loaded; `--no-reload` only writes it |
| `backup <file>` | Copies the database into one file, which replaces an older copy |

What changes the tenants file shows the change and asks first; `--yes` skips the question. `plan`,
`company`, `billing` and `plans` change nothing that another service knows, so they do not ask. For
a tenant that pays, `plan` and `billing` change it at Stripe as well.

`remove` is one step of several: `contentgun-assets` refuses it while the bucket holds a bundle of
the tenant. `bin/tenant remove` in `cg-infra` runs it at the right time, and "Deleting a tenant" in
`docs/server-setup.md` there has all steps.

## Payments

The tenants pay through Stripe, by direct debit or by card. The webapp leads the plan, the price, the
end and the billing address, and hands them on. Stripe leads the payment method, the invoices, the
tax and what is paid; a refund or a credit note is made in its Dashboard. Without
`STRIPE_SECRET_KEY` payments are off, and everything else works the same.

1. A tenant needs a plan that costs something and a complete billing address, with the mail address
   for the invoices. In another country of the EU it needs a VAT ID as well, because without one the
   tax of that country would be due.
2. `checkout`, or the button under "Plan", makes a link. It works once and for 24 hours.
3. On that page of Stripe the customer enters an account or a card, and comes back to `/danke`, a
   page that needs no sign-in.
4. From then on Stripe charges every month or every year, and mails each invoice once it is paid. Free
   months come first, for a year as well. Nobody pays for the time before the link was used.
5. After every change, Stripe calls `POST /webhooks/stripe`. The webapp takes that as a hint, asks
   Stripe for the state and stores it. Messages about other customers of the account are passed over.

| State on the console | What it means |
|---|---|
| `no payment method yet` | The customer has not used a link yet |
| `first charge on <day>` | The payment method is there, and the free months last until that day |
| `being charged` | Stripe collects the money. A direct debit takes some working days |
| `paid until <day>` | This is the last day that is paid. It stays when a customer has the bank return a direct debit later, which Stripe lists as a dispute |
| `payment failed` | Mostly, Stripe tries it again on its own |
| `problem with the invoice: …` | Stripe cannot write one, or not with the right tax. Mostly the billing address is wrong, and storing the right one settles it |
| `subscription ended` | Nothing is charged any more. Another link begins anew |

With one of the last three, everybody in `ADMIN_EMAILS` gets a mail. It locks nobody.

A change for a tenant that pays goes to Stripe first and is stored after that. If Stripe refuses it
or does not answer, it is not stored and has to be made again. What it does to the money:

- **Another plan or price** counts from that day on. The next invoice has the difference.
- **From months to years,** or the other way round, is charged at once, less what is left of the
  time that is paid.
- **An end** takes effect once that day is over, and gives no money back.
- **Another billing address** counts from the next invoice on.
- **The start and the free months** change nothing any more after the first charge.

### What it needs at Stripe

- **A key** for `STRIPE_SECRET_KEY`. In a sandbox that is its secret key. In the live account, make a
  restricted one with write access to Customers, Products, Prices, Checkout Sessions and
  Subscriptions, and read access to Invoices. Sandbox and live account know nothing of each other:
  whoever has paid in the one has no payment method in the other.
- **An event destination** for the address `<PUBLIC_APP_URL>/webhooks/stripe`, with the payload format
  Snapshot. Its signing secret is `STRIPE_WEBHOOK_SECRET`. The events are
  `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`,
  `invoice.paid`, `invoice.payment_failed` and `invoice.finalization_failed`. Stripe cannot reach a
  computer at home: leave the secret out there, and `payments` asks Stripe instead.
- **Stripe Tax** with a registration for the country of the company. Without one, the tax on every
  invoice is 0, and Stripe reports no error.
- **Some settings.** The mails about successful payments are on, because they bring the invoices. A
  subscription stays past due after all retries and is not canceled. Customers get no link to manage
  their subscriptions, or they cancel past the webapp.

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

ruff and pytest for the service, Biome, the TypeScript compiler and Vitest for the user interface.
No test reaches the network. `tests/tenants.export.toml` is what the webapp writes for three
tenants, and a test in `assets/tests` loads it with the code that reads it in production.

## Configuration

Settings come from the environment, and locally from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `TENANTS_FILE` | required | The file that the other services read. The webapp replaces it, so it has to be allowed to write into its folder |
| `ASSETS_BASE_URL` | required | Where `contentgun-assets` answers, `http://assets:8010` in production |
| `INTERNAL_KEY` | required | Its `INTERNAL_KEY`, at least 32 characters |
| `ADMIN_EMAILS` | required | Who signs in and manages every tenant, separated by commas |
| `CONTACT_EMAIL` | required | Where customers write to for another plan or another user |
| `HELP_VIDEO_URL` | | The address of the video on the help page. Without one the page has the steps only |
| `PUBLIC_APP_URL` | | The address of the web app. Stripe sends customers back to it, and a mail about a payment leads there. Required with `STRIPE_SECRET_KEY`, and with a live one only as `https://` |
| `STRIPE_SECRET_KEY` | | The key of the account at Stripe, or of a sandbox of it. Without one payments are off |
| `STRIPE_WEBHOOK_SECRET` | | The signing secret of the address that Stripe calls. Without one it does not exist, and only `payments` asks Stripe |
| `DATA_DIR` | `./data` | Where the database and the pictures of the templates lie, on a local disk; `/data` in the image |
| `MAIL` | `smtp` | `console` writes a line to the log in place of every mail, with the code for the sign-in |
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
