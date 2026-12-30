import asyncio
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app import audio
from app.audio import AudioError, PartPlan
from app.gemini import GeminiError, Part, PartResult
from app.store import AUDIO_FILE, PARTS_DIR, UPLOAD_FILE, Job, Store

logger = logging.getLogger(__name__)

RETRY_DELAYS_S: tuple[float, ...] = (5.0, 20.0, 60.0)
ATTEMPTS = 4
JOB_TIMEOUT_S = 3 * 3600
CANCEL_WAIT_S = 40.0
SHUTDOWN_WAIT_S = 10.0
MIN_PROMPT_TOKENS_PER_SECOND = 20


class Transcriber(Protocol):
    async def transcribe(self, part: Part) -> PartResult: ...


class JobFailed(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Limits:
    max_audio_seconds: int
    chunk_seconds: int
    gemini_concurrency: int
    max_jobs: int


def hours(seconds: float) -> str:
    return f"{seconds / 3600:.1f} hours"


def too_long(seconds: float, limit: float) -> str:
    return f"The recording is {hours(seconds)} long; the limit is {hours(limit)}."


class Runner:
    """The jobs in progress: one task per job, the audio of one job at a time, at most
    gemini_concurrency parts with Gemini across all jobs. Uploads still arriving count as jobs."""

    def __init__(self, store: Store, transcriber: Transcriber, limits: Limits):
        self._store = store
        self._transcriber = transcriber
        self._limits = limits
        self._tasks: dict[tuple[str, str], asyncio.Task[None]] = {}
        self._uploads: set[tuple[str, str]] = set()
        self._audio_slot = asyncio.Semaphore(1)
        self._gemini_slots = asyncio.Semaphore(limits.gemini_concurrency)

    @property
    def active(self) -> set[tuple[str, str]]:
        return set(self._tasks) | self._uploads

    def busy(self) -> bool:
        return len(self._tasks) + len(self._uploads) >= self._limits.max_jobs

    def running(self, tenant: str, job_id: str) -> bool:
        return (tenant, job_id) in self._tasks

    def receiving(self, tenant: str, job_id: str) -> None:
        self._uploads.add((tenant, job_id))

    def received(self, tenant: str, job_id: str) -> None:
        self._uploads.discard((tenant, job_id))

    def start(self, job: Job) -> None:
        key = (job.tenant, job.id)
        self._uploads.discard(key)
        self._tasks[key] = asyncio.create_task(self._run(job), name=f"job-{job.id}")

    async def cancel(self, tenant: str, job_id: str) -> None:
        task = self._tasks.get((tenant, job_id))
        if task is None:
            return
        task.cancel()
        await asyncio.wait({task}, timeout=CANCEL_WAIT_S)

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=SHUTDOWN_WAIT_S)

    async def _run(self, job: Job) -> None:
        started = time.monotonic()
        folder = self._store.folder(job.tenant, job.id)
        try:
            async with asyncio.timeout(JOB_TIMEOUT_S):
                results = await self._transcribe(job, folder)
        except JobFailed as exc:
            self._fail(job, exc.message)
        except TimeoutError:
            self._fail(job, f"Processing took longer than {JOB_TIMEOUT_S // 3600} hours.")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Job %s of tenant=%s failed unexpectedly", job.id, job.tenant)
            self._fail(job, "The transcription failed unexpectedly.")
        else:
            text = "\n\n".join(result.text for result in results if result.text)
            self._store.finish(job, "done", text=text)
            logger.info(
                "Transcribed tenant=%s id=%s seconds=%d parts=%d requests=%d prompt_tokens=%d "
                "output_tokens=%d chars=%d duration_s=%.1f",
                job.tenant,
                job.id,
                round(job.audio_seconds or 0),
                len(results),
                sum(result.requests for result in results),
                sum(result.prompt_tokens for result in results),
                sum(result.output_tokens for result in results),
                len(text),
                time.monotonic() - started,
            )
        finally:
            self._store.discard_audio(job.tenant, job.id)
            self._tasks.pop((job.tenant, job.id), None)

    def _fail(self, job: Job, message: str) -> None:
        self._store.finish(job, "failed", error=message)
        logger.warning("Transcription failed tenant=%s id=%s: %s", job.tenant, job.id, message)

    async def _transcribe(self, job: Job, folder: Path) -> list[PartResult]:
        upload = folder / UPLOAD_FILE
        flac = folder / AUDIO_FILE
        try:
            async with self._audio_slot:
                await audio.normalize(upload, flac, max_seconds=self._limits.max_audio_seconds)
                audio.discard(upload)
                duration = (await audio.probe(flac)).duration
                if duration is None or round(duration, 3) <= 0:
                    raise JobFailed("The recording contains no audio.")
                if duration > self._limits.max_audio_seconds:
                    raise JobFailed(too_long(duration, self._limits.max_audio_seconds))
                silences = await audio.detect_silence(flac, duration)
        except AudioError as exc:
            raise JobFailed(f"Audio processing failed: {exc.message}") from None
        plans = audio.plan_parts(duration, silences, target=self._limits.chunk_seconds)
        job.audio_seconds = round(duration, 1)
        job.parts_total = len(plans)
        self._store.write(job)
        logger.info(
            "Job %s of tenant=%s has %.1f seconds of audio in %d parts",
            job.id,
            job.tenant,
            duration,
            len(plans),
        )
        results: dict[int, PartResult] = {}
        try:
            async with asyncio.TaskGroup() as group:
                for plan in plans:
                    group.create_task(self._part(job, flac, plan, results))
        except ExceptionGroup as failures:
            raise _first_failure(failures) from None
        return [results[plan.index] for plan in plans]

    async def _part(
        self, job: Job, flac: Path, plan: PartPlan, results: dict[int, PartResult]
    ) -> None:
        total = job.parts_total or 1
        path = flac.parent / PARTS_DIR / f"part-{plan.index:03d}.flac"
        part = Part(
            path=path,
            label=f"{job.id}-{plan.index:03d}",
            seconds=plan.length,
            speech_ratio=plan.speech_ratio,
            language_codes=tuple(job.language_codes),
        )
        async with self._gemini_slots:
            try:
                try:
                    await audio.extract_part(flac, path, start=plan.start, length=plan.length)
                except AudioError as exc:
                    raise JobFailed(f"Audio processing failed: {exc.message}") from None
                result = await self._call(job, part, plan.index, total)
            finally:
                audio.discard(path)
        results[plan.index] = result
        job.parts_done = len(results)
        self._store.write(job)
        per_second = result.first_prompt_tokens / plan.length if plan.length else 0
        logger.info(
            "Part %d of %d of job %s of tenant=%s: %.1f seconds, requests=%d prompt_tokens=%d "
            "output_tokens=%d chars=%d prompt_tokens_per_second=%.1f",
            plan.index + 1,
            total,
            job.id,
            job.tenant,
            plan.length,
            result.requests,
            result.prompt_tokens,
            result.output_tokens,
            len(result.text),
            per_second,
        )
        if result.first_prompt_tokens and per_second < MIN_PROMPT_TOKENS_PER_SECOND:
            logger.warning(
                "Part %d of job %s of tenant=%s reports %.1f prompt tokens per second of audio; "
                "Gemini may have cut the audio short.",
                plan.index + 1,
                job.id,
                job.tenant,
                per_second,
            )

    async def _call(self, job: Job, part: Part, index: int, total: int) -> PartResult:
        attempt = 1
        while True:
            try:
                return await self._transcriber.transcribe(part)
            except GeminiError as exc:
                if not exc.retryable or attempt >= ATTEMPTS:
                    prefix = f"Part {index + 1} of {total}: " if total > 1 else ""
                    raise JobFailed(prefix + exc.message) from None
                delay = RETRY_DELAYS_S[min(attempt - 1, len(RETRY_DELAYS_S) - 1)]
                logger.info(
                    "Part %d of %d of job %s of tenant=%s failed on attempt %d (%s), retrying in "
                    "%g seconds",
                    index + 1,
                    total,
                    job.id,
                    job.tenant,
                    attempt,
                    exc.message,
                    delay,
                )
                await asyncio.sleep(delay)
                attempt += 1


def _first_failure(group: BaseExceptionGroup) -> BaseException:
    leaves = list(_leaves(group))
    for leaf in leaves:
        if isinstance(leaf, JobFailed):
            return leaf
    return leaves[0]


def _leaves(group: BaseExceptionGroup) -> Iterator[BaseException]:
    for exc in group.exceptions:
        if isinstance(exc, BaseExceptionGroup):
            yield from _leaves(exc)
        else:
            yield exc
