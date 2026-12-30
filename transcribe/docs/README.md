# API reference

Base URL in development: `http://127.0.0.1:8040`; in production the routes under `/v1` are on
`https://api.contentgun.de`, the signed URLs on `https://files.contentgun.de`.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/health` | no | Version of the service and of ffmpeg |
| `POST` | `/v1/transcriptions` | key | Takes a recording as the request body, answers `202` with the job |
| `GET` | `/v1/transcriptions/<id>` | key | The job: `202` while it runs, `200` with the transcript or the error |
| `DELETE` | `/v1/transcriptions/<id>` | key | Stops the job and deletes it with its transcript |
| `POST` | `/v1/transcriptions/uploads` | key | A signed URL for one recording, for a caller without a key |
| `PUT` | `/t/<token>` | the URL | Takes the recording, as `POST /v1/transcriptions` does |
| `GET` | `/t/<token>` | the URL | The job of that recording, as `GET /v1/transcriptions/<id>` does |

## Keys

`Authorization: Bearer <key>`, a key of a tenant, or `INTERNAL_KEY` together with
`X-Contentgun-Tenant: <tenant>`. A key in a query parameter is never accepted. Without a valid key
the answer is `401`; for a tenant without `transcribe = true`, `403` "Transcription is not enabled
for this tenant." on every route, the signed URLs included.

Errors always come as `{"ok": false, "error": "A full sentence."}`.

## POST /v1/transcriptions

The request body is the recording itself, not a form: `curl -T meeting.m4a`. Any container ffmpeg
reads with an audio track works: MP3, M4A, AAC, WAV, FLAC, OGG and Opus, WebM, MP4 and MOV, WMA,
AMR, AIFF, CAF and more. `Content-Type` is ignored.

| Query | Meaning |
|---|---|
| `language` | Up to five BCP-47 codes, comma-separated, such as `de-DE` or `de-DE,en-US`. Without it, `LANGUAGE_CODES` of the server, or the model detects the language |

Before it answers, the service streams the body to disk and reads its format. The answer is then
`202`:

```json
{"ok": true, "id": "tr_8oZ…", "status": "processing", "created_at": "2026-12-09T10:00:00Z",
 "expires_at": null, "bytes": 48213004, "audio_seconds": 5412.3, "parts_done": 0,
 "parts_total": null, "language_codes": ["de-DE"]}
```

| Status | When |
|---|---|
| `400` | The body is empty, the recording is longer than `MAX_AUDIO_SECONDS`, or `language` is malformed |
| `413` | The body is larger than `MAX_UPLOAD_BYTES`, by its `Content-Length` before anything is read, or while it arrives |
| `415` | The body is no audio or video file with a readable audio track |
| `503` | `MAX_JOBS` jobs and uploads are in progress, or the disk lacks the space for the recording plus 1 GiB |

## GET /v1/transcriptions/&lt;id&gt;

`202` with the job while it runs; `parts_total` is known once the recording is converted, and
`parts_done` counts up. When it ends, `200`:

- `"status": "done"` with `"text"`, the transcript as plain text, parts and utterances separated by a blank line.
- `"status": "failed"` with `"error"`, for example `"Part 2 of 5: Gemini rejected the request (HTTP 400): …"`.

`expires_at` is set once the job ends: the transcript is kept `TRANSCRIPT_TTL_HOURS` from then on.
An unknown id, an expired job and a job of another tenant are all `404`.

## DELETE /v1/transcriptions/&lt;id&gt;

Stops a job that runs, deletes its audio and its transcript, and answers `{"ok": true}`.

## POST /v1/transcriptions/uploads

For a caller that must not hold a key, such as the code execution environment of Claude: the remote
MCP server asks for the URL with `INTERNAL_KEY`, and Claude runs `curl` with it. Needs
`INTERNAL_KEY` and `PUBLIC_FILES_URL` on the server, else `501`.

```json
{"ok": true, "id": "tr_8oZ…", "upload_url": "https://files.contentgun.de/t/acme.tr_8oZ….1765274400.Xk…?language=de-DE",
 "expires_at": "2026-12-09T10:15:00Z", "max_bytes": 1073741824, "max_seconds": 18000}
```

`language` works as with `POST /v1/transcriptions` and ends up in the URL.

## PUT /t/&lt;token&gt; and GET /t/&lt;token&gt;

`PUT` takes the recording within 15 minutes, once: a second upload is `409`, an expired URL `403`.
A refused upload, a broken-off one included, leaves the URL usable. `GET` answers like
`GET /v1/transcriptions/<id>` for as long as the job lasts; before the upload it is `404`. A URL
with a wrong signature is `403`.

The URL is the access to the transcript. The service never logs it.

## GET /health

```json
{"ok": true, "service": "contentgun-transcribe", "version": "0.1.0", "ffmpeg": "7.1.3-0+deb13u1"}
```

The service does not start without ffmpeg.
