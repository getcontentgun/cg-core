# Limits, parts and costs

## The model

The service transcribes with `gemini-3.5-transcribe` (`GEMINI_MODEL`) through the `generateContent`
endpoint of the Gemini API, verbatim, without speaker labels and without word timestamps.

| Limit | Value | What the service does |
|---|---|---|
| Audio per request | 1 hour; 30 minutes with speaker labels or word timestamps, which the service never switches on | Cuts every recording into parts of at most 59 minutes |
| Beyond the limit | The audio is cut off silently, and the answer still reports success | The cuts make this unreachable. Gemini counts 25 prompt tokens per second of audio, measured on 2026-12-14; a part that reports fewer than 20 is logged as a warning |
| Output per request | Not documented. A longer answer ends with `finishReason: "CONTINUATION"` and a token | Sends the request again with the token, up to 6 requests per part, and joins the texts |
| Files API | 2 GB per file, files kept 48 hours | Uploads each part on its own and deletes it after its request, after a failure too |
| Empty answers | Now and then an answer with HTTP 200 and no text | Retries a part with more than 5 % speech |

## How a recording is cut

1. **Convert.** ffmpeg turns the first audio track into mono 16 kHz FLAC, on the file's timeline,
   without tags, and stops at `MAX_AUDIO_SECONDS` plus one second. The upload is deleted.
2. **Measure and find silences.** `ffprobe` gives the length; `silencedetect` lists every stretch
   quieter than -35 dB of at least 0.6 seconds.
3. **Plan.** A recording up to `CHUNK_SECONDS` is one part. Otherwise each cut lies in the middle
   of the longest silence in the 3 minutes before the target, or at the target without one. A last
   part shorter than 60 seconds joins the one before it while that stays within 59 minutes.
4. **Transcribe.** Each part is cut out, sent to Gemini and deleted, `GEMINI_CONCURRENCY` at a time
   across all jobs. The audio of only one job is converted at a time.
5. **Join.** The texts of the parts, in order, separated by a blank line. A part that fails for good
   fails the job.

With the default of 3000 seconds, a four-hour meeting is five parts. `CHUNK_SECONDS` takes 300 to
3480; 3480 is the hard limit of 3540 seconds minus the 60 seconds of the shortest last part, so a
short tail always joins.

**Why not always the longest part.** Every continuation request sends the audio of the part again,
and Google bills its tokens again. A part that needs two requests costs its audio twice. Before the
first release, transcribe a long real recording with `scripts/try_gemini.py`, once with
`--chunk-seconds 3000` and once with `1500`: when parts of 3000 seconds need more than one request,
lower `CHUNK_SECONDS`.

## Retries and timeouts

| What | Value |
|---|---|
| Attempts per part | 4, after waits of 5, 20 and 60 seconds |
| Retried | HTTP 429, 408 and 5xx, timeouts, connection errors, answers that are no JSON, no candidate, an upload Google did not confirm, a file Google could not process, an empty transcript of a part with speech, an invalid continuation |
| Not retried | A rejected key, any other 4xx, blocked audio, `MAX_TOKENS`, any other finish reason, more than 6 requests |
| One attempt | `GEMINI_TIMEOUT_S`, 900 seconds: upload, processing (at most 120 seconds) and every request |
| Deleting a file at Google | 30 seconds, outside the attempt |
| ffmpeg | 1800 seconds per run; 60 seconds for reading the format of an upload |
| A whole job | 3 hours |

## Upload and disk

- `MAX_UPLOAD_BYTES` is checked against `Content-Length` before anything is read, and again while
  the body arrives.
- A recording is refused with `503` while the free space of `DATA_DIR` is below its size, or
  `MAX_UPLOAD_BYTES` without a `Content-Length`, plus 1 GiB.
- A job holds its upload, then its FLAC (about 65 MB per hour) and the parts in progress. Everything
  but the transcript is deleted when the job ends.
- `MAX_JOBS` counts jobs in progress and uploads still arriving.

## Restarts

A job is a task of the process. A restart ends the jobs in progress: at its start the service marks
them `failed` with "The service restarted while this recording was being transcribed. Upload it
again." and deletes their audio. Every ten minutes it removes expired jobs, folders of uploads that
never finished, and marks jobs as failed that are processing without a task.

## Costs

At Google's list price, `gemini-3.5-transcribe` costs about 0.003 USD per minute of audio and 12 USD
per million output tokens: an hour of a meeting comes to roughly 0.30 USD. Every continuation
request bills the audio of its part again, and failed attempts are billed too. The log line of every
part names its requests and tokens, and `bin/usage` in `cg-infra` adds up the minutes per tenant.

## Data

- The audio leaves the server: each part goes to the Gemini API and is deleted there after its
  request. An upload that breaks off leaves its pieces in Google's unfinished upload session.
- Google does not use the data of a paid-tier key to improve its products; it does use the data of
  a free-tier key.
- The Gemini API offers no EU data residency.
- The log holds tenants, ids, sizes, lengths and counts, never transcript text, keys or the signed
  URLs.
