import asyncio
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.errors import as_sentence

logger = logging.getLogger(__name__)
# httpx logs every request URL on INFO, and the upload URL of Google is a capability.
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://generativelanguage.googleapis.com"
MIME_TYPE = "audio/flac"
UPLOAD_PIECE_BYTES = 8 * 1024 * 1024
FILE_POLL_S = 2.0
FILE_PROCESSING_LIMIT_S = 120.0
FILE_DELETE_TIMEOUT_S = 30.0
MAX_REQUESTS = 6
EMPTY_SPEECH_RATIO = 0.05
ERROR_DETAIL_CHARS = 200
COMPLETE = (None, "STOP", "FINISH_REASON_UNSPECIFIED")
REDACTED = "[redacted]"
GOOGLE_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{35}")
NOT_CONFIRMED = "Gemini did not confirm the audio upload."


class GeminiError(Exception):
    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True)
class Part:
    path: Path
    label: str
    seconds: float
    speech_ratio: float
    language_codes: tuple[str, ...]


@dataclass(frozen=True)
class PartResult:
    text: str
    requests: int
    prompt_tokens: int
    first_prompt_tokens: int
    output_tokens: int


def scrub(text: str, api_key: str) -> str:
    key = api_key.strip()
    if key:
        text = text.replace(key, REDACTED)
    return GOOGLE_API_KEY_PATTERN.sub(REDACTED, text)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise GeminiError("Gemini returned a response that is not valid JSON.", retryable=True)
    return body


def _reasons(body: dict[str, Any]) -> set[str]:
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    details = error.get("details") if isinstance(error.get("details"), list) else []
    return {
        entry["reason"]
        for entry in details
        if isinstance(entry, dict) and isinstance(entry.get("reason"), str)
    }


def _http_error(response: httpx.Response, api_key: str) -> GeminiError:
    code = response.status_code
    if code == 429:
        return GeminiError("Gemini rate limit reached (HTTP 429).", retryable=True)
    if code == 408:
        return GeminiError("Gemini timed out the request (HTTP 408).", retryable=True)
    if code >= 500:
        return GeminiError(f"Gemini is unavailable (HTTP {code}).", retryable=True)
    if code < 400:
        return GeminiError(f"Gemini returned an unexpected response (HTTP {code}).", retryable=True)
    try:
        body = response.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if code in (401, 403) or "API_KEY_INVALID" in _reasons(body):
        return GeminiError(f"Gemini rejected the API key (HTTP {code}).", retryable=False)
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    message = error.get("message") if isinstance(error.get("message"), str) else ""
    detail = scrub(" ".join(message.split()), api_key)[:ERROR_DETAIL_CHARS].strip()
    if not detail:
        return GeminiError(f"Gemini rejected the request (HTTP {code}).", retryable=False)
    return GeminiError(
        f"Gemini rejected the request (HTTP {code}): {as_sentence(detail)}", retryable=False
    )


def _texts(candidate: dict[str, Any]) -> list[str]:
    content = candidate.get("content") if isinstance(candidate.get("content"), dict) else {}
    parts = content.get("parts") if isinstance(content.get("parts"), list) else []
    texts = []
    for part in parts:
        if not isinstance(part, dict) or part.get("thought"):
            continue
        text = part.get("text")
        if not isinstance(text, str) or not text.strip():
            spoken = part.get("audioTranscription")
            text = spoken.get("text") if isinstance(spoken, dict) else None
        if isinstance(text, str) and text.strip():
            texts.append(text.strip())
    return texts


def _count(usage: dict[str, Any], key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


class Gemini:
    """Transcribes one part through the REST API of Gemini: the Files API takes the audio,
    generateContent transcribes it, and the file is deleted afterwards, after a failure too."""

    def __init__(self, client: httpx.AsyncClient, *, api_key: str, model: str, timeout_s: float):
        if not api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not set.")
        self._client = client
        self._api_key = api_key.strip()
        self._model = model
        self._timeout_s = timeout_s

    async def transcribe(self, part: Part) -> PartResult:
        name: str | None = None
        try:
            async with asyncio.timeout(self._timeout_s):
                uploaded = await self._upload(part)
                name = uploaded["name"]
                uri = await self._wait_until_active(uploaded)
                return await self._generate(part, uri)
        except TimeoutError:
            raise GeminiError(
                f"Gemini did not answer within {self._timeout_s:g} seconds.", retryable=True
            ) from None
        except httpx.TimeoutException:
            raise GeminiError("Gemini did not answer in time.", retryable=True) from None
        except httpx.TransportError:
            raise GeminiError("Gemini could not be reached.", retryable=True) from None
        finally:
            if name:
                await self._delete(name, part.label)

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        headers = {"x-goog-api-key": self._api_key, **kwargs.pop("headers", {})}
        response = await self._client.request(method, url, headers=headers, **kwargs)
        if not response.is_success:
            raise _http_error(response, self._api_key)
        return response

    async def _upload(self, part: Part) -> dict[str, Any]:
        size = part.path.stat().st_size
        started = await self._request(
            "POST",
            "/upload/v1beta/files",
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": MIME_TYPE,
            },
            json={"file": {"display_name": part.label}},
        )
        upload_url = started.headers.get("x-goog-upload-url")
        if not upload_url:
            raise GeminiError(NOT_CONFIRMED, retryable=True)
        offset = 0
        with part.path.open("rb") as handle:
            while True:
                piece = await asyncio.to_thread(handle.read, UPLOAD_PIECE_BYTES)
                last = offset + len(piece) >= size
                response = await self._client.post(
                    upload_url,
                    content=piece,
                    headers={
                        "X-Goog-Upload-Command": "upload, finalize" if last else "upload",
                        "X-Goog-Upload-Offset": str(offset),
                    },
                )
                if not response.is_success:
                    raise _http_error(response, self._api_key)
                offset += len(piece)
                status = response.headers.get("x-goog-upload-status")
                if last:
                    if status != "final":
                        raise GeminiError(NOT_CONFIRMED, retryable=True)
                    break
                if status != "active":
                    raise GeminiError(NOT_CONFIRMED, retryable=True)
        uploaded = _json(response).get("file")
        if not (
            isinstance(uploaded, dict)
            and isinstance(uploaded.get("name"), str)
            and isinstance(uploaded.get("uri"), str)
        ):
            raise GeminiError(NOT_CONFIRMED, retryable=True)
        return uploaded

    async def _wait_until_active(self, uploaded: dict[str, Any]) -> str:
        deadline = time.monotonic() + FILE_PROCESSING_LIMIT_S
        current = uploaded
        while current.get("state") == "PROCESSING":
            if time.monotonic() >= deadline:
                raise GeminiError(
                    "Gemini did not finish processing the uploaded audio within "
                    f"{FILE_PROCESSING_LIMIT_S:g} seconds.",
                    retryable=True,
                )
            await asyncio.sleep(FILE_POLL_S)
            current = _json(await self._request("GET", f"/v1beta/{uploaded['name']}"))
        if current.get("state") == "FAILED":
            raise GeminiError("Gemini could not process the uploaded audio.", retryable=True)
        uri = current.get("uri")
        if not isinstance(uri, str) or not uri:
            raise GeminiError(NOT_CONFIRMED, retryable=True)
        return uri

    async def _generate(self, part: Part, uri: str) -> PartResult:
        config: dict[str, Any] = {"mode": "VERBATIM", "diarization": False, "word_timestamp": False}
        if part.language_codes:
            config["language_codes"] = list(part.language_codes)
        body: dict[str, Any] = {
            "contents": [
                {"role": "user", "parts": [{"fileData": {"file_uri": uri, "mime_type": MIME_TYPE}}]}
            ],
            "generationConfig": {"audioTranscriptionConfig": config},
        }
        texts: list[str] = []
        prompt_tokens = output_tokens = first_prompt_tokens = 0
        tokens_seen: set[str] = set()
        token: str | None = None
        for request in range(1, MAX_REQUESTS + 1):
            payload = body if token is None else {**body, "continuationToken": token}
            answer = _json(
                await self._request(
                    "POST", f"/v1beta/models/{self._model}:generateContent", json=payload
                )
            )
            usage = (
                answer.get("usageMetadata") if isinstance(answer.get("usageMetadata"), dict) else {}
            )
            prompt_tokens += _count(usage, "promptTokenCount")
            if request == 1:
                first_prompt_tokens = _count(usage, "promptTokenCount")
            output_tokens += _count(usage, "candidatesTokenCount")
            output_tokens += _count(usage, "thoughtsTokenCount")
            candidates = answer.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                feedback = answer.get("promptFeedback")
                reason = feedback.get("blockReason") if isinstance(feedback, dict) else None
                if reason:
                    raise GeminiError(
                        f"Gemini blocked the audio (reason {reason}).", retryable=False
                    )
                raise GeminiError("Gemini returned no candidate.", retryable=True)
            candidate = candidates[0] if isinstance(candidates[0], dict) else {}
            texts.extend(_texts(candidate))
            reason = candidate.get("finishReason")
            if reason == "CONTINUATION":
                token = candidate.get("continuationToken")
                if not isinstance(token, str) or not token or token in tokens_seen:
                    raise GeminiError("Gemini returned an invalid continuation.", retryable=True)
                tokens_seen.add(token)
                continue
            if reason == "MAX_TOKENS":
                raise GeminiError(
                    "Gemini stopped at its output limit; lower CHUNK_SECONDS.", retryable=False
                )
            if reason not in COMPLETE:
                raise GeminiError(
                    f"Gemini stopped early (finish reason {reason}).", retryable=False
                )
            break
        else:
            raise GeminiError(
                f"Gemini needed more than {MAX_REQUESTS} requests for one part; "
                "lower CHUNK_SECONDS.",
                retryable=False,
            )
        text = "\n\n".join(texts)
        if not text and part.speech_ratio > EMPTY_SPEECH_RATIO:
            raise GeminiError(
                "Gemini returned an empty transcript although the audio is not silent.",
                retryable=True,
            )
        return PartResult(text, request, prompt_tokens, first_prompt_tokens, output_tokens)

    async def _delete(self, name: str, label: str) -> None:
        deletion = asyncio.create_task(self._send_delete(name, label))
        try:
            await asyncio.shield(deletion)
        except asyncio.CancelledError:
            await asyncio.wait({deletion})
            raise

    async def _send_delete(self, name: str, label: str) -> None:
        try:
            async with asyncio.timeout(FILE_DELETE_TIMEOUT_S):
                await self._request("DELETE", f"/v1beta/{name}")
        except Exception as exc:
            kind = exc.message if isinstance(exc, GeminiError) else type(exc).__name__
            logger.warning("Could not delete the Gemini file of %s: %s", label, kind)


def new_client(timeout_s: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=BASE_URL, timeout=httpx.Timeout(timeout_s), trust_env=False)
