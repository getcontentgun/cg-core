import contextlib
import json
import logging
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from app.tenants import NAME
from app.tokens import ID

logger = logging.getLogger(__name__)

Status = Literal["processing", "done", "failed"]

JOBS = "jobs"
STATUS_FILE = "status.json"
TRANSCRIPT_FILE = "transcript.txt"
UPLOAD_FILE = "upload"
AUDIO_FILE = "audio.flac"
PARTS_DIR = "parts"
RESTARTED = "The service restarted while this recording was being transcribed. Upload it again."
LOST = "The transcription of this recording stopped. Upload it again."


def now() -> int:
    return int(time.time())


def timestamp(seconds: int | None) -> str | None:
    if seconds is None:
        return None
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class Job:
    id: str
    tenant: str
    created_at: int
    bytes: int
    language_codes: list[str] = field(default_factory=list)
    status: Status = "processing"
    expires_at: int | None = None
    audio_seconds: float | None = None
    parts_total: int | None = None
    parts_done: int = 0
    error: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        job = cls(**{name: data[name] for name in cls.__dataclass_fields__ if name in data})
        if job.status not in ("processing", "done", "failed"):
            raise ValueError(f"Unknown status {job.status!r}.")
        return job

    def public(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "ok": True,
            "id": self.id,
            "status": self.status,
            "created_at": timestamp(self.created_at),
            "expires_at": timestamp(self.expires_at),
            "bytes": self.bytes,
            "audio_seconds": self.audio_seconds,
            "parts_done": self.parts_done,
            "parts_total": self.parts_total,
            "language_codes": self.language_codes,
        }
        if self.status == "failed":
            body["error"] = self.error
        return body


class Store:
    """One folder per job, DATA_DIR/jobs/<tenant>/<id>/, with status.json, the transcript once it
    is done, and the audio while it is worked on. Status writes are synchronous, so nothing on
    the event loop can come between a check and a write."""

    def __init__(self, data_dir: Path, ttl_hours: int):
        self.root = data_dir / JOBS
        self.ttl_seconds = ttl_hours * 3600

    def folder(self, tenant: str, job_id: str) -> Path:
        if not (NAME.fullmatch(tenant) and ID.fullmatch(job_id)):
            raise ValueError("Not a tenant name and a job id.")
        return self.root / tenant / job_id

    def claim(self, tenant: str, job_id: str) -> Path:
        """The new folder of a job; FileExistsError when the id was taken already."""
        folder = self.folder(tenant, job_id)
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir()
        return folder

    def write(self, job: Job) -> None:
        folder = self.folder(job.tenant, job.id)
        partial = folder / f".{STATUS_FILE}.partial"
        try:
            partial.write_text(json.dumps(asdict(job)), encoding="utf-8")
            os.replace(partial, folder / STATUS_FILE)
        except FileNotFoundError:
            logger.info("Job %s was deleted while it was written.", job.id)
        except OSError as exc:
            logger.error("Could not write the status of job %s: %s", job.id, exc.strerror)

    def finish(
        self, job: Job, status: Status, *, text: str | None = None, error: str | None = None
    ) -> None:
        folder = self.folder(job.tenant, job.id)
        if text is not None:
            try:
                (folder / TRANSCRIPT_FILE).write_text(text, encoding="utf-8")
            except FileNotFoundError:
                return
            except OSError as exc:
                logger.error("Could not write the transcript of job %s: %s", job.id, exc.strerror)
                status, error = "failed", "The transcript could not be stored."
        job.status = status
        job.error = error
        job.expires_at = now() + self.ttl_seconds
        self.write(job)

    def read(self, tenant: str, job_id: str) -> Job | None:
        """A job that exists and has not expired."""
        try:
            folder = self.folder(tenant, job_id)
            job = Job.from_dict(json.loads((folder / STATUS_FILE).read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, OSError):
            return None
        if job.tenant != tenant or job.id != job_id:
            return None
        if job.expires_at is not None and job.expires_at <= now():
            return None
        return job

    def transcript(self, job: Job) -> str | None:
        try:
            return (self.folder(job.tenant, job.id) / TRANSCRIPT_FILE).read_text(encoding="utf-8")
        except OSError:
            return None

    def remove(self, tenant: str, job_id: str) -> None:
        shutil.rmtree(self.folder(tenant, job_id), ignore_errors=True)

    def discard_audio(self, tenant: str, job_id: str) -> None:
        folder = self.folder(tenant, job_id)
        for name in (UPLOAD_FILE, AUDIO_FILE):
            with contextlib.suppress(OSError):
                (folder / name).unlink(missing_ok=True)
        shutil.rmtree(folder / PARTS_DIR, ignore_errors=True)

    def sweep(self, active: set[tuple[str, str]], *, startup: bool = False) -> int:
        """Removes expired jobs and folders without a status, and fails jobs that are processing
        without a task, after a restart or a lost write. Folders in active are left alone."""
        removed = 0
        if not self.root.is_dir():
            return removed
        for tenant_dir in sorted(self.root.iterdir()):
            if not (tenant_dir.is_dir() and NAME.fullmatch(tenant_dir.name)):
                continue
            for folder in sorted(tenant_dir.iterdir()):
                key = (tenant_dir.name, folder.name)
                if key in active or not (folder.is_dir() and ID.fullmatch(folder.name)):
                    continue
                if not (folder / STATUS_FILE).exists():
                    shutil.rmtree(folder, ignore_errors=True)
                    removed += 1
                    continue
                job = self.read(*key)
                if job is None:
                    shutil.rmtree(folder, ignore_errors=True)
                    removed += 1
                elif job.status == "processing":
                    self.discard_audio(*key)
                    self.finish(job, "failed", error=RESTARTED if startup else LOST)
                    logger.warning(
                        "Transcription failed tenant=%s id=%s: %s", job.tenant, job.id, job.error
                    )
        return removed

    def free_bytes(self) -> int:
        self.root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.root).free
