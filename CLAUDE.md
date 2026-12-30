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

`assets`, `publish` and `transcribe` have a `bin/development`, a `bin/test` and a `bin/smoke` each.
`.github/workflows/ci.yml` runs the suites on every push, builds the four images and smoke-tests
them, and on a tag `vX.Y.Z` publishes them to GHCR, see `assets/docs/docker.md`.

## What has to stay in step

- **The tenants file is read four times.** `assets` checks every key; `mcp/accounts.py` parses `emails` and `domains` on its own, and `assets/tests/test_mcp_remote_accounts.py` pins that both map a file alike, spell `DOMAIN` alike and take and refuse the same domains; `contentgun-transcribe` reads `api_keys` and `transcribe`, `contentgun-publish` reads `api_keys` and `publish`. `assets` only checks `transcribe` and `publish`; the other three ignore every key they do not read, which the parity test pins for `mcp/accounts.py` with both in its file. The remote server reads the file again when it changes and keeps the addresses and domains read before when the new file is invalid or gone. `assets` refuses a key it does not know, at its start and at a reload, so a new key such as `domains`, `transcribe` or `publish` goes into a production file only after the image that knows it is deployed.
- **The JSON formatter exists four times,** in `assets/app/logs.py`, `mcp/logs.py`, `publish/app/logs.py` and `transcribe/app/logs.py`, because no service imports from another. All write the same fields, `mcp` without `request_id`; `test_both_services_write_the_same_fields` compares those of `assets` and `mcp`. JSON goes to stdout and text to stderr: Docker's `journald` driver files every line on stderr as an error.
- **The tests of the posting tools in `mcp` know `publish` from `assets/tests/fake_publish.py` only.** `test_the_tools_refuse_what_the_service_refuses_and_nothing_else` compares `problem_of()` in `mcp/publishing.py` with the rules there. When `publish` changes a rule, both have to follow by hand.
- **The version lives in four files,** `assets/app/__init__.py`, `mcp/version.py`, `publish/app/__init__.py` and `transcribe/app/__init__.py`, because no service imports from another. `bin/release` sets them together, and the example in `assets/docs/health.md` with them; `assets/tests/test_ci.py` fails when they differ.

## Conventions

- Identifiers, comments, log lines and docs are English. User-facing German texts stand next to their English version; the `CLAUDE.md` of the service names them.
- The repository is public. Examples use the tenants `acme`, `studio` and `solo`, addresses under `.example` and paths such as `/path/to/…`.
- Error envelope: `{"ok": false, "error": "A full sentence."}`. Error strings end with a period.
- Versioned paths `/v1/<resource>`; `/health` stays unversioned.
- Bearer only. A key in a query parameter is never accepted.
- Dependencies are pinned with `==` in `requirements.txt`; dev-only tools live in `requirements-dev.txt`. The pins of `publish` and `transcribe` follow those of `assets`.
- **Python 3.11 is the floor.** Development runs 3.13. `tomllib` is the newest feature in use, and ruff's `target-version` is `py311` so the `UP` rules cannot introduce newer syntax.
- **The `bin/` scripts run on the bash 3.2 of macOS.** There, an apostrophe in a heredoc inside `$(...)` breaks the parsing of the whole script.
- Commits follow Conventional Commits (`feat:`, `fix:`, `chore:`).
