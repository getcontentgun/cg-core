# CLAUDE.md

## What this is

The services of ContentGun in one public repository. They share one version, one release and one
deployment.

| Folder | Service | What it does |
|---|---|---|
| `assets/` | `contentgun-assets` | Renders cards and carousels, keeps files and uploads, and has the built-in bundle |
| `mcp/` | `contentgun-mcp` | The MCP servers for claude.ai and for the Claude desktop app |
| `publish/` | `contentgun-publish` | Publishes and plans posts on the social networks and reads their numbers |
| `transcribe/` | `contentgun-transcribe` | Turns a recording into text |
| `webapp/` | `contentgun-webapp` | Keeps the tenants with their plans, users and keys, writes the tenants file for the others, has Stripe charge them, and is the web app: customers find their templates, the help and their settings there, and the admin manages all of them |

Every folder has a `CLAUDE.md` of its own with the rules for its code, and `assets/bundles/` one for
templates. Every service is its own Docker build context, has its own requirements and imports
nothing from another one. The virtualenv and the tests of `mcp/` are in `assets/`. The server, its
`compose.yaml`, its `Caddyfile` and `bin/deploy` are in the private repository `cg-infra`.

## Commands

```
bin/test              # linters and tests of all services; bin/test --lint for the linters only
bin/release           # the next minor version of all services: test, commit, push, tag, wait for CI
bin/release X.Y.Z     # another version
```

`assets`, `publish`, `transcribe` and `webapp` have a `bin/development`, a `bin/test` and a
`bin/smoke` each. `.github/workflows/ci.yml` runs the suites on every push, builds the five images
and smoke-tests them, and on a tag `vX.Y.Z` publishes them to GHCR, see `assets/docs/docker.md`.

## What has to stay in step

- **The tenants file is written by `webapp` and read four times.** `webapp/app/tenants_file.py` writes it, and `assets/tests/test_webapp_export.py` reads `webapp/tests/tenants.export.toml`, what it writes for three tenants, with the code of `assets` and `mcp`. A new key needs a change on both sides. `assets` checks every key; `mcp/accounts.py` parses `emails` and `domains` on its own, and `assets/tests/test_mcp_remote_accounts.py` pins that both map a file alike, spell `DOMAIN` alike and take and refuse the same domains; `contentgun-transcribe` reads `api_keys` and `transcribe`, `contentgun-publish` reads `api_keys` and `publish`. `assets` only checks `transcribe` and `publish`; the other three ignore every key they do not read, which the parity test pins for `mcp/accounts.py` with both in its file. The remote server reads the file again when it changes and keeps the addresses and domains read before when the new file is invalid or gone. `assets` refuses a key it does not know, at its start and at a reload, so a new key such as `domains`, `transcribe` or `publish` goes into a production file only after the image that knows it is deployed.
- **What a name, an address and a domain look like is in `webapp/app/rules.py` once more,** because `webapp` checks them before they get into its database. `assets/tests/test_webapp_rules.py` compares it with `assets` and `mcp`.
- **The sign-in with a code exists twice,** in `mcp/login.py` for claude.ai and in `webapp/app/login.py` for the web app, and so does what sends the mail. The limits are the same, and a hole in one of them is a hole in both.
- **The frame of the mails exists three times,** in `webapp/app/`, `mcp/` and `publish/app/`: `mails.py`, and in `mail_templates/` the files `base.html.j2` and `styles.html.j2`. `assets/tests/test_mails.py` fails when the copies differ. Every mail is a `.txt.j2` and an `.html.j2` next to them, which say the same. The logo is loaded from `https://app.contentgun.de/mail/`, out of `webapp/frontend/public/mail/`, because not every relay passes on pictures that are embedded in a mail. Mails that are out go on loading it, so its address has to stay.
- **`webapp` shows what `assets` says about the templates,** asked with the `INTERNAL_KEY`: `GET /v1/admin/tenants/{name}/bundles` for the bundles that a tenant can be given, `GET /v1/templates` and `GET /v1/guide` for what it sees, `POST /v1/render` for the pictures, and `GET /v1/guide/pictures/…` for the still of a template that videos are cut with. `webapp/app/assets.py` reads the answers. `assets/tests/test_tenant_bundles.py` pins what the first looks like. `assets/tests/test_webapp_previews.py` has the requests for the pictures made by `webapp/app/preview_requests.py` and sends them to `/v1/render`, so a new rule there does not end in a template without a picture.
- **The German for the templates is in `webapp`,** in `frontend/src/lib/templates.ts`: by the name of a template what it is called, what it is for and how its prompt begins, and by the name of a field what that is called. A new name needs an entry, or customers see the English description of its `template.toml`.
- **The JSON formatter exists five times,** in `assets/app/logs.py`, `mcp/logs.py`, `publish/app/logs.py`, `transcribe/app/logs.py` and `webapp/app/logs.py`, because no service imports from another. All write the same fields, `mcp` without `request_id`; `test_both_services_write_the_same_fields` compares those of `assets` and `mcp`. JSON goes to stdout and text to stderr: Docker's `journald` driver files every line on stderr as an error.
- **The tests of the posting tools in `mcp` know `publish` from `assets/tests/fake_publish.py` only.** `test_the_tools_refuse_what_the_service_refuses_and_nothing_else` compares `problem_of()` in `mcp/publishing.py` with the rules there. When `publish` changes a rule, both have to follow by hand.
- **The version lives in five files,** `assets/app/__init__.py`, `mcp/version.py`, `publish/app/__init__.py`, `transcribe/app/__init__.py` and `webapp/app/__init__.py`, because no service imports from another. `bin/release` sets them together, and the example in `assets/docs/health.md` with them; `assets/tests/test_ci.py` fails when they differ.

## Conventions

- Identifiers, comments, log lines and docs are English. User-facing German texts stand next to their English version; the `CLAUDE.md` of the service names them. The user interface of `webapp` is German only.
- The repository is public. Examples use the tenants `acme`, `studio` and `solo`, addresses under `.example` and paths such as `/path/to/…`.
- Error envelope: `{"ok": false, "error": "A full sentence."}`. Error strings end with a period.
- Versioned paths `/v1/<resource>`; `/health` stays unversioned, and so do the routes under `/api/` in `webapp`, which only its own user interface uses.
- Bearer only, except for the cookie of `webapp`. A key in a query parameter is never accepted.
- Dependencies are pinned with `==` in `requirements.txt`; dev-only tools live in `requirements-dev.txt`. The pins of `publish`, `transcribe` and `webapp` follow those of `assets`. The packages of `webapp/frontend` have exact versions in `package.json` and a lockfile.
- **Python 3.11 is the floor.** Development runs 3.13. `tomllib` is the newest feature in use, and ruff's `target-version` is `py311` so the `UP` rules cannot introduce newer syntax.
- **The `bin/` scripts run on the bash 3.2 of macOS.** There, an apostrophe in a heredoc inside `$(...)` breaks the parsing of the whole script.
- Commits follow Conventional Commits (`feat:`, `fix:`, `chore:`).
