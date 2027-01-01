# cg-core

The services behind [ContentGun](https://contentgun.de), which turns texts into social media posts:
it renders cards and carousels from HTML templates, publishes them, and lets Claude do both in a
chat.

| Folder | Service | What it does | Documentation |
|---|---|---|---|
| [`assets/`](assets/) | `contentgun-assets` | Renders cards as PNG and carousels as PDF with headless Chromium, and keeps files behind URLs | [README](assets/README.md), [API](assets/docs/README.md) |
| [`mcp/`](mcp/) | `contentgun-mcp` | The MCP server that claude.ai connects to, and a local one for the Claude desktop app | [README](assets/docs/mcp/README.md), [remote server](assets/docs/mcp/remote.md) |
| [`publish/`](publish/) | `contentgun-publish` | Puts finished posts on Instagram, Facebook, TikTok, YouTube and LinkedIn, at once or at a planned time | [README](publish/README.md), [API](publish/docs/README.md) |
| [`transcribe/`](transcribe/) | `contentgun-transcribe` | Turns a recording into plain text, through the Gemini API | [README](transcribe/README.md), [API](transcribe/docs/README.md) |
| [`webapp/`](webapp/) | `contentgun-webapp` | Keeps the tenants, with their plans, users and keys, has Stripe charge them, and is the web app: customers find their templates and their settings there, and an admin manages all of them | [README](webapp/README.md) |

Each service runs on its own. `mcp` is a client of `assets`, `publish` and `transcribe`, `publish`
has `assets` keep the media of a post, and `webapp` writes the file from which the others know the
tenants, and has `assets` draw the templates that it shows.

## Development

Python 3.11 or newer, for `transcribe` ffmpeg, and for the user interface of `webapp` Node.js 24 or
newer. Every service has a virtualenv of its own, except `mcp`, which shares the one of `assets`:

```
for service in assets publish transcribe webapp; do
  (cd "$service" && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt)
done
assets/.venv/bin/python -m playwright install chromium
npm --prefix webapp/frontend ci --ignore-scripts
```

`bin/development` in the folder of a service starts it, once its `.env` exists; the README there
names the settings. The tests need neither a `.env` nor the network:

```
bin/test
```

runs the linters and the suites of all services. `bin/test` in the folder of a service runs only
those of that one.

## Images and releases

All services share one version. `bin/release` tags it, and CI tests, builds and publishes the five
images `ghcr.io/getcontentgun/{assets,mcp,publish,transcribe,webapp}:X.Y.Z`, see
[CI and releases](assets/docs/docker.md#ci-and-releases).

## License

MIT, see [LICENSE](LICENSE). It covers the code, not the name ContentGun and its logo.
