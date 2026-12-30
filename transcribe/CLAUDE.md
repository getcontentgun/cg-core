# CLAUDE.md

## What this is

`contentgun-transcribe` is the transcription service of ContentGun: a recording in, plain text out,
through Google's `gemini-3.5-transcribe`. It runs as the container `transcribe` next to `assets`,
`mcp` and `publish` on the server described in `cg-infra`. `README.md` has the overview and the
settings, `docs/README.md` the API, `docs/limits.md` the limits, parts and costs.

It is thin on purpose. No database, no queue, no storage service, no SDK of Google: a job is a
folder on disk and a task of the one process. Keep it that way; a need for more state is a decision
to discuss first.

## Layout

| Module | Role |
|---|---|
| `app/main.py` | `create_app()`, the lifespan, the regular sweep |
| `app/config.py` | The settings |
| `app/tenants.py`, `app/auth.py` | The tenants file read leniently, key checks, the switch `transcribe` |
| `app/tokens.py` | The signed URLs `<tenant>.<id>.<expiry>.<signature>` |
| `app/routers/transcriptions.py` | The routes, the upload to disk and its checks |
| `app/store.py` | The folder of a job, its status, the sweep |
| `app/jobs.py` | The task of a job: convert, cut, transcribe the parts, join |
| `app/audio.py` | ffmpeg and ffprobe, the plan of the parts |
| `app/gemini.py` | The REST client of Gemini: Files API, generateContent, continuations, delete |
| `app/errors.py`, `app/logs.py`, `app/request_id.py` | Copied from `cg-core/assets`, same envelope and log fields |

## Things that will bite you

- **The tenants file is shared, and contentgun-assets is strict about it.** `contentgun-assets` refuses a key it does not know, at its start and at `POST /v1/admin/reload`. `transcribe = true` goes into a production file only once the deployed `assets` knows the key. This service reads only `api_keys` and `transcribe` and ignores the rest, like the MCP server does with `emails` and `domains`; never make it strict, or the next new key of `assets` stops it.
- **Gemini without the SDK.** `app/gemini.py` speaks the REST API with httpx because the SDK blocks the event loop in its upload, switches to aiohttp when that is installed and picks up keys from the environment. The wire format is the one the SDK sends: the upload in pieces of 8 MiB, the piece requests without `x-goog-api-key`, `fileData` with `file_uri` and `mime_type`, `audioTranscriptionConfig` with snake-case keys. `tests/test_gemini.py` pins it; change it only against the real API.
- **Continuations are ours to follow.** The SDK follows `finishReason: "CONTINUATION"` without being asked; this client does it in `_generate()`, with the same body plus `continuationToken`. Without the loop every long part fails. Each continuation bills the audio of the part again, which is what `CHUNK_SECONDS` trades against.
- **Only `STOP`, an unspecified or a missing finish reason count as complete.** Anything else fails the part, `MAX_TOKENS` included, without a retry: the same part would stop at the same place.
- **The file at Google is deleted in `finally`, shielded.** A cancelled job, a timeout and a failure all delete it; a file left behind lives 48 hours at Google with the audio of a customer.
- **ffmpeg only opens what it is allowed to.** `INPUT_GUARD` in `app/audio.py` restricts the protocols to `file` and the demuxers to a list of audio and video containers. Without it, an upload that is a playlist (HLS, concat) makes ffmpeg open what the playlist names. A demuxer that is missing from the list refuses a format with `415`; add it there and to the test in `tests/test_audio.py`.
- **The upload routes declare no body parameter.** FastAPI would read the body before the dependencies run. Without one, the key, the switch, `Content-Length`, `MAX_JOBS` and the free disk are checked before the first byte, and curl, which sends `Expect: 100-continue`, never transfers a refused recording.
- **Status writes are synchronous.** `Store.write()` and `Store.finish()` run on the event loop without an `await`, so a `DELETE` cannot come between a check and a write. `Store.write()` creates no folder: a job deleted meanwhile stays deleted.
- **A folder is claimed with `mkdir`.** That is what makes a signed URL take one recording: the second `PUT` finds the folder and gets `409`. A refused upload removes its folder, so the URL stays usable.
- **The sweep must not touch what is in progress.** `Runner.active` holds the jobs with a task and the uploads still arriving; the regular sweep skips them and removes folders without a status, which are uploads that never finished.
- **A restart fails the running jobs.** They are tasks of the process. The startup sweep marks them failed; nothing resumes. `--workers` would give every process its own jobs and its own limits: never add it.
- **Log lines are counted.** `bin/usage` in `cg-infra` counts the lines that start with `Transcribed tenant=` and adds up their `seconds=`, the seconds of audio. Keep that start and that key, keep `seconds=` once in the line, and start no other line like that or like the counted lines of `assets` (`Upload received tenant=`, `Rendering tenant=`). A failure is a WARNING line with `tenant=`. Retries are INFO, so they do not count as errors.
- **Never log transcript text, a key or a signed URL.** httpx logs every request URL at INFO, and the upload URL of Google is a capability, so `app/gemini.py` raises its logger to WARNING.
- **The tests pin their environment.** `tests/conftest.py` sets the variables before the app is imported, so neither the shell nor `.env` changes what the suite tests. Tests that run ffmpeg are marked `requires_ffmpeg`; CI passes `--require-ffmpeg`, which fails them instead of skipping.

## Conventions

The conventions all services share are in the `CLAUDE.md` of `cg-core`. Here also:

- Besides `/health`, `/t/…` stays unversioned, the URLs handed to callers.
- Changing an endpoint means updating `docs/README.md`; a setting goes into `README.md`, `.env.example` and, when it is a limit, `docs/limits.md`.
