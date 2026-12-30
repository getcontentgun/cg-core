import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app import gemini
from app.gemini import Gemini, GeminiError, Part

KEY = "AIzaFakeKeyForTheContentGunTranscribeTest"
MODEL = "gemini-3.5-transcribe"
NAME = "files/x7k2m9p4q1"
URI = f"https://generativelanguage.googleapis.com/v1beta/{NAME}"
UPLOAD_URL = "https://generativelanguage.googleapis.com/upload/v1beta/files?upload_id=u1"
GENERATE = f"/v1beta/models/{MODEL}:generateContent"


def answer(*texts: str, reason: str | None = "STOP", token: str | None = None, prompt=1500):
    parts = [{"text": "Thinking first.", "thought": True}]
    parts += [{"text": text} for text in texts]
    candidate = {"content": {"role": "model", "parts": parts}}
    if reason is not None:
        candidate["finishReason"] = reason
    if token is not None:
        candidate["continuationToken"] = token
    return httpx.Response(
        200,
        json={
            "candidates": [candidate],
            "usageMetadata": {
                "promptTokenCount": prompt,
                "candidatesTokenCount": 40,
                "thoughtsTokenCount": 5,
            },
        },
    )


class Google:
    """The REST API of Gemini as the client sees it, with every request recorded."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.answers: list[httpx.Response] = [answer("Hallo zusammen.", "Guten Morgen.")]
        self.states = ["ACTIVE"]
        self.start: httpx.Response | None = None
        self.final_status = "final"
        self.delete_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/upload/v1beta/files" and "upload_id" not in request.url.params:
            return self.start or httpx.Response(200, headers={"x-goog-upload-url": UPLOAD_URL})
        if path == "/upload/v1beta/files":
            if request.headers["x-goog-upload-command"] != "upload, finalize":
                return httpx.Response(200, headers={"x-goog-upload-status": "active"})
            file = {"name": NAME, "uri": URI, "mimeType": "audio/flac", "state": self.states[0]}
            return httpx.Response(
                200, headers={"x-goog-upload-status": self.final_status}, json={"file": file}
            )
        if request.method == "GET" and path == f"/v1beta/{NAME}":
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            return httpx.Response(200, json={"name": NAME, "uri": URI, "state": state})
        if request.method == "POST" and path == GENERATE:
            return self.answers.pop(0)
        if request.method == "DELETE":
            return httpx.Response(self.delete_status, json={})
        return httpx.Response(404, json={"error": {"code": 404, "message": "Not found."}})

    def calls(self) -> list[tuple[str, str]]:
        return [(request.method, request.url.path) for request in self.requests]

    def bodies(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests if r.url.path == GENERATE]


@pytest.fixture
def part(tmp_path: Path) -> Part:
    path = tmp_path / "part-000.flac"
    path.write_bytes(b"fLaC" + bytes(1000))
    return Part(path, "tr_abc-000", 3000.0, 0.8, ("de-DE",))


def client_for(google: Google, timeout_s: float = 600) -> Gemini:
    http = httpx.AsyncClient(base_url=gemini.BASE_URL, transport=httpx.MockTransport(google))
    return Gemini(http, api_key=KEY, model=MODEL, timeout_s=timeout_s)


async def test_one_part_is_uploaded_transcribed_and_deleted(part):
    google = Google()
    result = await client_for(google).transcribe(part)
    assert result.text == "Hallo zusammen.\n\nGuten Morgen."
    assert (result.requests, result.prompt_tokens, result.output_tokens) == (1, 1500, 45)
    assert google.calls() == [
        ("POST", "/upload/v1beta/files"),
        ("POST", "/upload/v1beta/files"),
        ("POST", GENERATE),
        ("DELETE", f"/v1beta/{NAME}"),
    ]
    start, upload, generate, delete = google.requests
    assert start.headers["x-goog-upload-protocol"] == "resumable"
    assert start.headers["x-goog-upload-command"] == "start"
    assert start.headers["x-goog-upload-header-content-length"] == "1004"
    assert start.headers["x-goog-upload-header-content-type"] == "audio/flac"
    assert json.loads(start.content) == {"file": {"display_name": "tr_abc-000"}}
    assert upload.headers["x-goog-upload-offset"] == "0"
    assert upload.content == part.path.read_bytes()
    assert [r.headers.get("x-goog-api-key") for r in google.requests] == [KEY, None, KEY, KEY]
    assert google.bodies()[0] == {
        "contents": [
            {"role": "user", "parts": [{"fileData": {"file_uri": URI, "mime_type": "audio/flac"}}]}
        ],
        "generationConfig": {
            "audioTranscriptionConfig": {
                "mode": "VERBATIM",
                "diarization": False,
                "word_timestamp": False,
                "language_codes": ["de-DE"],
            }
        },
    }
    assert not any(KEY in str(r.url) or KEY.encode() in r.content for r in google.requests)


async def test_without_language_codes_the_model_detects_the_language(part):
    google = Google()
    await client_for(google).transcribe(Part(part.path, part.label, 60.0, 1.0, ()))
    assert (
        "language_codes" not in google.bodies()[0]["generationConfig"]["audioTranscriptionConfig"]
    )


async def test_a_large_part_goes_up_in_pieces_with_their_offsets(part, monkeypatch):
    monkeypatch.setattr(gemini, "UPLOAD_PIECE_BYTES", 400)
    google = Google()
    await client_for(google).transcribe(part)
    pieces = [r for r in google.requests if "upload_id" in r.url.params]
    assert [
        (r.headers["x-goog-upload-command"], r.headers["x-goog-upload-offset"]) for r in pieces
    ] == [
        ("upload", "0"),
        ("upload", "400"),
        ("upload, finalize", "800"),
    ]
    assert b"".join(r.content for r in pieces) == part.path.read_bytes()


async def test_a_file_in_processing_is_polled_until_it_is_active(part, monkeypatch):
    monkeypatch.setattr(gemini, "FILE_POLL_S", 0)
    google = Google()
    google.states = ["PROCESSING", "ACTIVE"]
    await client_for(google).transcribe(part)
    assert google.calls().count(("GET", f"/v1beta/{NAME}")) == 2


async def test_a_continuation_is_followed_with_its_token_and_merged(part):
    google = Google()
    google.answers = [
        answer("Erster Teil.", reason="CONTINUATION", token="dG9rZW4="),
        answer("Zweiter Teil.", prompt=1500),
    ]
    result = await client_for(google).transcribe(part)
    assert result.text == "Erster Teil.\n\nZweiter Teil."
    assert (result.requests, result.prompt_tokens, result.first_prompt_tokens) == (2, 3000, 1500)
    first, second = google.bodies()
    assert "continuationToken" not in first
    assert second == {**first, "continuationToken": "dG9rZW4="}


async def test_too_many_continuations_fail_for_good(part):
    google = Google()
    google.answers = [
        answer(f"Teil {n}.", reason="CONTINUATION", token=f"t{n}")
        for n in range(gemini.MAX_REQUESTS)
    ]
    with pytest.raises(GeminiError) as raised:
        await client_for(google).transcribe(part)
    assert raised.value.retryable is False
    assert "lower CHUNK_SECONDS" in raised.value.message
    assert google.calls()[-1][0] == "DELETE"


@pytest.mark.parametrize(
    ("response", "message", "retryable"),
    [
        (httpx.Response(429, json={}), "Gemini rate limit reached (HTTP 429).", True),
        (httpx.Response(503, json={}), "Gemini is unavailable (HTTP 503).", True),
        (httpx.Response(403, json={}), "Gemini rejected the API key (HTTP 403).", False),
        (
            httpx.Response(
                400,
                json={"error": {"message": f"Key {KEY} is wrong", "details": [{"reason": "x"}]}},
            ),
            "Gemini rejected the request (HTTP 400): Key [redacted] is wrong.",
            False,
        ),
        (
            httpx.Response(400, json={"error": {"details": [{"reason": "API_KEY_INVALID"}]}}),
            "Gemini rejected the API key (HTTP 400).",
            False,
        ),
        (httpx.Response(200, text="<html>proxy</html>"), "not valid JSON", True),
        (answer(reason="MAX_TOKENS"), "output limit", False),
        (answer("Teil.", reason="SAFETY"), "finish reason SAFETY", False),
        (answer(), "empty transcript", True),
        (httpx.Response(200, json={"promptFeedback": {"blockReason": "OTHER"}}), "blocked", False),
        (httpx.Response(200, json={"candidates": []}), "no candidate", True),
        (answer("Teil.", reason="CONTINUATION"), "invalid continuation", True),
    ],
)
async def test_failures_say_whether_a_retry_can_help(part, response, message, retryable):
    google = Google()
    google.answers = [response]
    with pytest.raises(GeminiError) as raised:
        await client_for(google).transcribe(part)
    assert message in raised.value.message
    assert raised.value.retryable is retryable
    assert google.calls()[-1] == ("DELETE", f"/v1beta/{NAME}")


async def test_an_empty_transcript_of_a_silent_part_is_fine(part):
    google = Google()
    google.answers = [answer()]
    result = await client_for(google).transcribe(Part(part.path, part.label, 60.0, 0.01, ()))
    assert result.text == ""


async def test_an_upload_that_is_not_finalized_is_retryable_and_leaves_nothing_to_delete(part):
    google = Google()
    google.final_status = "active"
    with pytest.raises(GeminiError) as raised:
        await client_for(google).transcribe(part)
    assert raised.value.retryable is True
    assert "DELETE" not in [method for method, _ in google.calls()]


async def test_a_failed_delete_keeps_the_result(part, caplog):
    google = Google()
    google.delete_status = 500
    result = await client_for(google).transcribe(part)
    assert result.text
    assert "Could not delete the Gemini file of tr_abc-000" in caplog.text


async def test_the_time_limit_covers_the_whole_part_and_the_file_is_still_deleted(part):
    google = Google()

    async def slow(request: httpx.Request) -> httpx.Response:
        if request.url.path == GENERATE:
            await asyncio.sleep(5)
        return google(request)

    http = httpx.AsyncClient(base_url=gemini.BASE_URL, transport=httpx.MockTransport(slow))
    client = Gemini(http, api_key=KEY, model=MODEL, timeout_s=0.2)
    with pytest.raises(GeminiError) as raised:
        await client.transcribe(part)
    assert raised.value.retryable is True
    assert "within 0.2 seconds" in raised.value.message
    assert google.calls()[-1] == ("DELETE", f"/v1beta/{NAME}")


async def test_a_cancelled_part_still_deletes_its_file(part):
    google = Google()
    started = asyncio.Event()

    async def hanging(request: httpx.Request) -> httpx.Response:
        if request.url.path == GENERATE:
            started.set()
            await asyncio.sleep(60)
        return google(request)

    http = httpx.AsyncClient(base_url=gemini.BASE_URL, transport=httpx.MockTransport(hanging))
    task = asyncio.create_task(
        Gemini(http, api_key=KEY, model=MODEL, timeout_s=600).transcribe(part)
    )
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert google.calls()[-1] == ("DELETE", f"/v1beta/{NAME}")


def test_a_blank_key_is_refused():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        Gemini(httpx.AsyncClient(), api_key=" ", model=MODEL, timeout_s=60)
