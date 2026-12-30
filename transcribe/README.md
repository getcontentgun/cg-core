# contentgun-transcribe

The transcription service of ContentGun: it takes a recording, a meeting of up to five hours for
example, and returns its transcript as plain text. Google's `gemini-3.5-transcribe` does the
transcription through the Gemini API; the service converts the recording with ffmpeg, cuts it into
parts the model takes, and joins the texts of the parts.

It is deliberately thin: no database, no queue, no storage service. A job is a folder on disk, the
upload answers at once with an id, and the caller fetches the transcript with that id. A job that
runs while the service restarts fails and has to be uploaded again.

The service is reachable for a tenant only when the tenants file of ContentGun switches it on with
`transcribe = true`. Customers reach it on `api.contentgun.de/v1/transcriptions` with their API key,
and through the remote MCP server, `contentgun-mcp`, which hands Claude a signed URL for the upload
and the transcript.

## API in short

```
curl -sS -X POST -T meeting.m4a -H "Authorization: Bearer $API_KEY" "http://127.0.0.1:8040/v1/transcriptions?language=de-DE"
curl -sS -H "Authorization: Bearer $API_KEY" http://127.0.0.1:8040/v1/transcriptions/<id>
```

The first answers `202` with the job; the second answers `202` while it runs and `200` with
`"status": "done"` and `"text"`, or `"status": "failed"` and `"error"`. Every route is in
[docs/README.md](docs/README.md).

## Running it locally

Needs Python 3.11 or newer and ffmpeg (`brew install ffmpeg`).

```
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
```

In `.env`, set `GEMINI_API_KEY` and put a key from `openssl rand -hex 32` into `API_KEYS`. Then:

```
bin/development
```

It checks the setup and serves `http://127.0.0.1:8040`. With its reload on, every change of the code
restarts the process, which fails the jobs in progress.

## Tests

```
bin/test
```

ruff, then pytest. No test reaches the network: Google is a fake transport. The tests that need
ffmpeg are skipped without it, and CI runs with `--require-ffmpeg`, which fails them instead.

`scripts/try_gemini.py` transcribes a recording against the real API without the service, and
prints per part how many requests, prompt tokens per second and characters it took:

```
.venv/bin/python scripts/try_gemini.py meeting.m4a --chunk-seconds 3000 --language de-DE
```

## Configuration

Settings come from the environment, and locally from `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | required | Key of the Gemini API, of a paid-tier project |
| `GEMINI_MODEL` | `gemini-3.5-transcribe` | |
| `GEMINI_TIMEOUT_S` | `900` | One attempt at one part: upload, processing and every request of it |
| `GEMINI_CONCURRENCY` | `2` | Parts with Gemini at the same time, across all jobs |
| `API_KEYS` | | Keys in plain text for the one tenant `default`, with transcription on. Not with `TENANTS_FILE` |
| `TENANTS_FILE` | | The tenants file of ContentGun, see below |
| `INTERNAL_KEY` | | Key of the remote MCP server, at least 32 characters; also signs the upload URLs |
| `PUBLIC_FILES_URL` | | Base of the signed URLs, `https://files.contentgun.de` in production. Required with `INTERNAL_KEY` |
| `DATA_DIR` | `./data` | Where the jobs lie; `/data` in the image |
| `MAX_UPLOAD_BYTES` | `1073741824` | Largest recording, 1 GiB |
| `MAX_AUDIO_SECONDS` | `18000` | Longest recording, 5 hours |
| `CHUNK_SECONDS` | `3000` | Target length of a part, 300 to 3480, see [docs/limits.md](docs/limits.md) |
| `MAX_JOBS` | `4` | Jobs and uploads at the same time; above it a recording gets `503` |
| `TRANSCRIPT_TTL_HOURS` | `24` | How long a transcript is kept after it is done |
| `LANGUAGE_CODES` | | Language hint for recordings sent without one, such as `de-DE`; empty detects the language |
| `LOG_FORMAT` | `text` | `json` in production: one JSON object per line on stdout |

A missing or invalid setting stops the start with a sentence that names it.

## Tenants

With `TENANTS_FILE`, the service reads the same file as `contentgun-assets`, but only two keys of
each tenant: `api_keys`, the hashes of its keys, and `transcribe`:

```
[tenants.acme]
api_keys = ["sha256:…"]
transcribe = true
```

Every other key is left to `contentgun-assets`, which refuses keys it does not know: `transcribe`
needs a version of it that knows the key, see [CLAUDE.md](CLAUDE.md). The service reads the file
again when it changes, and keeps what it read before when the new file is invalid. A tenant without
`transcribe = true` gets `403` on every route.

## Image

```
docker build -t contentgun-transcribe .
bin/smoke contentgun-transcribe
```

`bin/release` in the root of `cg-core` releases all services with one version, and CI publishes
`ghcr.io/getcontentgun/transcribe:X.Y.Z` with the other images; `bin/deploy X.Y.Z` in `cg-infra`
deploys them together.
