import asyncio
import logging
import re
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.requests import ClientDisconnect

from app import audio
from app.auth import CurrentTenant, enabled
from app.errors import ApiError
from app.jobs import Runner, too_long
from app.store import UPLOAD_FILE, Job, Store, now, timestamp
from app.tokens import ID, INVALID, Signer, new_id

logger = logging.getLogger(__name__)

router = APIRouter()

LANGUAGE_CODE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")
MAX_LANGUAGE_CODES = 5
WRITE_BATCH_BYTES = 1024 * 1024
DISK_RESERVE_BYTES = 1024 * 1024 * 1024
UNKNOWN = "Unknown transcription. A transcript is kept for a limited time after it is done."
NO_AUDIO = "The upload is not an audio or video file with a sound track that can be read."


def language_codes(value: str | None, default: tuple[str, ...]) -> list[str]:
    if value is None or not value.strip():
        return list(default)
    codes = [code.strip() for code in value.split(",") if code.strip()]
    if len(codes) > MAX_LANGUAGE_CODES or not all(LANGUAGE_CODE.fullmatch(c) for c in codes):
        raise ApiError(
            400,
            "language must be up to five BCP-47 language codes such as de-DE, separated by commas.",
        )
    return codes


def _readable_size(size: int) -> str:
    return f"{size / 1024 / 1024:.0f} MB"


async def _save_body(request: Request, path: Path, limit: int) -> int:
    too_large = ApiError(413, f"A recording must be at most {_readable_size(limit)}.")
    size = 0
    batch = bytearray()
    with path.open("wb") as handle:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise too_large
            batch += chunk
            if len(batch) >= WRITE_BATCH_BYTES:
                await asyncio.to_thread(handle.write, batch)
                batch = bytearray()
        if batch:
            await asyncio.to_thread(handle.write, batch)
    return size


def _job_answer(store: Store, job: Job) -> JSONResponse:
    body = job.public()
    if job.status == "done":
        text = store.transcript(job)
        if text is None:
            raise ApiError(404, UNKNOWN)
        body["text"] = text
    return JSONResponse(body, status_code=202 if job.status == "processing" else 200)


async def _accept(request: Request, tenant: str, job_id: str, codes: list[str]) -> JSONResponse:
    settings = request.app.state.settings
    store: Store = request.app.state.store
    runner: Runner = request.app.state.runner
    limit = settings.max_upload_bytes
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise ApiError(413, f"A recording must be at most {_readable_size(limit)}.")
    if runner.busy():
        raise ApiError(
            503, "The service is busy with other recordings. Try again in a few minutes."
        )
    needed = (int(declared) if declared.isdigit() else limit) + DISK_RESERVE_BYTES
    if store.free_bytes() < needed:
        logger.error("Refused a recording of tenant=%s for lack of disk space", tenant)
        raise ApiError(503, "The service is short of disk space. Try again later.")
    try:
        folder = store.claim(tenant, job_id)
    except FileExistsError:
        raise ApiError(409, "This URL has taken a recording already. Ask for a new one.") from None
    runner.receiving(tenant, job_id)
    started = False
    try:
        try:
            size = await _save_body(request, folder / UPLOAD_FILE, limit)
        except ClientDisconnect:
            logger.info("An upload of tenant=%s broke off", tenant)
            raise ApiError(400, "The upload broke off.") from None
        if size == 0:
            raise ApiError(400, "The upload is empty.")
        try:
            probe = await audio.probe(folder / UPLOAD_FILE, audio.PROBE_TIMEOUT_S)
        except audio.AudioError as exc:
            logger.info("Refused an upload of tenant=%s: %s", tenant, exc.message)
            raise ApiError(415, NO_AUDIO) from None
        if probe.audio_streams < 1:
            raise ApiError(415, NO_AUDIO)
        if probe.duration is not None and probe.duration > settings.max_audio_seconds:
            raise ApiError(400, too_long(probe.duration, settings.max_audio_seconds))
        job = Job(
            id=job_id,
            tenant=tenant,
            created_at=now(),
            bytes=size,
            language_codes=codes,
            audio_seconds=round(probe.duration, 1) if probe.duration is not None else None,
        )
        store.write(job)
        runner.start(job)
        started = True
    finally:
        runner.received(tenant, job_id)
        if not started:
            store.remove(tenant, job_id)
    logger.info(
        "Transcription accepted tenant=%s id=%s bytes=%d format=%s",
        tenant,
        job_id,
        size,
        probe.format_name or "unknown",
    )
    return JSONResponse(job.public(), status_code=202)


def _signer(request: Request) -> Signer:
    signer: Signer | None = request.app.state.signer
    if signer is None:
        raise ApiError(501, "Signed URLs need INTERNAL_KEY on this server.")
    return signer


def _known(job_id: str) -> str:
    if not ID.fullmatch(job_id):
        raise ApiError(404, UNKNOWN)
    return job_id


@router.post("/v1/transcriptions", status_code=202)
async def create_transcription(
    request: Request, tenant: CurrentTenant, language: str | None = None
) -> JSONResponse:
    codes = language_codes(language, request.app.state.settings.default_language_codes)
    return await _accept(request, tenant.name, new_id(), codes)


@router.post("/v1/transcriptions/uploads")
async def create_upload(
    request: Request, tenant: CurrentTenant, language: str | None = None
) -> JSONResponse:
    settings = request.app.state.settings
    codes = language_codes(language, ())
    ticket = _signer(request).issue(tenant.name)
    url = f"{settings.public_files_url.rstrip('/')}/t/{ticket.token}"
    if codes:
        url += f"?language={','.join(codes)}"
    logger.info("Upload URL issued tenant=%s id=%s", tenant.name, ticket.id)
    return JSONResponse(
        {
            "ok": True,
            "id": ticket.id,
            "upload_url": url,
            "expires_at": timestamp(ticket.expires_at),
            "max_bytes": settings.max_upload_bytes,
            "max_seconds": settings.max_audio_seconds,
        }
    )


@router.get("/v1/transcriptions/{job_id}")
async def get_transcription(request: Request, job_id: str, tenant: CurrentTenant) -> JSONResponse:
    store: Store = request.app.state.store
    job = store.read(tenant.name, _known(job_id))
    if job is None:
        raise ApiError(404, UNKNOWN)
    return _job_answer(store, job)


@router.delete("/v1/transcriptions/{job_id}")
async def delete_transcription(
    request: Request, job_id: str, tenant: CurrentTenant
) -> JSONResponse:
    store: Store = request.app.state.store
    runner: Runner = request.app.state.runner
    if store.read(tenant.name, _known(job_id)) is None:
        raise ApiError(404, UNKNOWN)
    await runner.cancel(tenant.name, job_id)
    store.remove(tenant.name, job_id)
    logger.info("Transcription deleted tenant=%s id=%s", tenant.name, job_id)
    return JSONResponse({"ok": True})


@router.put("/t/{token}", status_code=202)
async def upload_with_url(
    request: Request, token: str, language: str | None = None
) -> JSONResponse:
    claim = _signer(request).check(token)
    if claim.expires_at <= now():
        raise ApiError(403, "The upload URL has expired. Ask for a new one.")
    tenants = request.app.state.tenants
    tenant = tenants.find(claim.tenant)
    if tenant is None:
        raise ApiError(403, INVALID)
    enabled(tenant)
    codes = language_codes(language, request.app.state.settings.default_language_codes)
    return await _accept(request, tenant.name, claim.id, codes)


@router.get("/t/{token}")
async def get_with_url(request: Request, token: str) -> JSONResponse:
    claim = _signer(request).check(token)
    store: Store = request.app.state.store
    tenant = request.app.state.tenants.find(claim.tenant)
    if tenant is None:
        raise ApiError(403, INVALID)
    enabled(tenant)
    job = store.read(claim.tenant, claim.id)
    if job is None:
        raise ApiError(404, UNKNOWN)
    return _job_answer(store, job)
