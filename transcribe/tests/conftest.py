import os

API_KEY = "test-key-of-the-suite"
INTERNAL_KEY = "internal-key-of-the-test-suite-0123456789"
GEMINI_KEY = "AIzaFakeKeyForTheContentGunTranscribeTest"

# Assigned, not setdefault: an exported variable in the developer's shell or a line in .env
# must not silently change what the suite is testing. A blank value counts as unset.
os.environ["GEMINI_API_KEY"] = GEMINI_KEY
os.environ["API_KEYS"] = API_KEY
os.environ["TENANTS_FILE"] = ""
os.environ["INTERNAL_KEY"] = ""
os.environ["PUBLIC_FILES_URL"] = ""
os.environ["LANGUAGE_CODES"] = ""
os.environ["LOG_FORMAT"] = "text"

import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import shutil  # noqa: E402
import struct  # noqa: E402
import wave  # noqa: E402
from collections.abc import AsyncIterator, Sequence  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from asgi_lifespan import LifespanManager  # noqa: E402

from app import jobs  # noqa: E402
from app.config import Settings  # noqa: E402
from app.gemini import GeminiError, Part, PartResult  # noqa: E402
from app.main import create_app  # noqa: E402
from app.tenants import Tenants  # noqa: E402

FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
SAMPLE_RATE = 8000
TONE_HZ = 440.0
TONE_PEAK = 16_000


def key_hash(key: str) -> str:
    return f"sha256:{hashlib.sha256(key.encode('utf-8')).hexdigest()}"


def write_tenants_file(path: Path, tenants: dict[str, dict[str, Any]]) -> Path:
    """A tenants file with one table per tenant. JSON values are valid TOML values."""
    lines = []
    for name, table in tenants.items():
        lines.append(f"[tenants.{json.dumps(name)}]")
        lines.extend(f"{key} = {json.dumps(value)}" for key, value in table.items())
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_wav(path: Path, pattern: Sequence[float] = (2.0,)) -> Path:
    """Tone and silence by turns: the first entry of pattern is seconds of tone, the second of
    silence, and so on."""
    step = 2 * math.pi * TONE_HZ / SAMPLE_RATE
    frames = bytearray()
    for position, seconds in enumerate(pattern):
        count = round(seconds * SAMPLE_RATE)
        if position % 2:
            frames += bytes(2 * count)
        else:
            tone = (round(TONE_PEAK * math.sin(step * sample)) for sample in range(count))
            frames += struct.pack(f"<{count}h", *tone)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(bytes(frames))
    return path


@dataclass
class FakeTranscriber:
    """Answers every part with its label, or with the errors queued for it."""

    calls: list[Part] = field(default_factory=list)
    errors: list[GeminiError] = field(default_factory=list)
    hold: Any = None

    async def transcribe(self, part: Part) -> PartResult:
        self.calls.append(part)
        if self.hold is not None:
            await self.hold.wait()
        if self.errors:
            raise self.errors.pop(0)
        return PartResult(
            text=f"Text of {part.label[-3:]}.",
            requests=1,
            prompt_tokens=round(part.seconds * 25),
            first_prompt_tokens=round(part.seconds * 25),
            output_tokens=10,
        )


def settings_for(tmp_path: Path, **changes: Any) -> Settings:
    values: dict[str, Any] = {"data_dir": tmp_path / "data"}
    return Settings(**(values | changes))


@asynccontextmanager
async def running(
    config: Settings,
    transcriber: FakeTranscriber | None = None,
    tenants: Tenants | None = None,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(config, tenants=tenants, transcriber=transcriber or FakeTranscriber())
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            client.app = app
            yield client


@pytest.fixture(autouse=True)
def no_retry_delays(monkeypatch):
    monkeypatch.setattr(jobs, "RETRY_DELAYS_S", (0.0, 0.0, 0.0))


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    if FFMPEG_AVAILABLE:
        return
    missing = pytest.mark.skip(reason="ffmpeg and ffprobe are not on the PATH.")
    for item in items:
        if item.get_closest_marker("requires_ffmpeg") is not None:
            item.add_marker(missing)


def pytest_addoption(parser):
    parser.addoption(
        "--require-ffmpeg",
        action="store_true",
        help="Fail a test marked requires_ffmpeg instead of skipping it.",
    )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if (
        report.skipped
        and item.config.getoption("--require-ffmpeg")
        and item.get_closest_marker("requires_ffmpeg")
    ):
        report.outcome = "failed"
        report.longrepr = "Skipped although --require-ffmpeg is set: ffmpeg is missing."
