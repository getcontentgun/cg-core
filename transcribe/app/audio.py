import asyncio
import contextlib
import json
import logging
import math
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
SAMPLE_RATE = 16_000
SILENCE_FILTER = "silencedetect=noise=-35dB:d=0.6"
TIMELINE_FILTER = "aresample=async=1000:first_pts=0"
FFMPEG_TIMEOUT_S = 1800
PROBE_TIMEOUT_S = 60
KILL_WAIT_S = 5.0
STDERR_LOG_CHARS = 300
WINDOW_S = 180.0
MIN_PART_S = 60.0
HARD_LIMIT_S = 3540.0
# Demuxers only, so that ffmpeg never opens what a playlist (hls, concat, dash) points to.
FORMATS = "aac,ac3,aiff,amr,asf,avi,caf,eac3,flac,flv,matroska,mov,mp3,mpeg,mpegts,ogg,w64,wav,wv"
INPUT_GUARD = ("-protocol_whitelist", "file", "-format_whitelist", FORMATS)
NOT_FOUND = "{program} was not found. Install it, for example with: brew install ffmpeg"
VERSION_PATTERN = re.compile(r"^ffmpeg version (\S+)", re.MULTILINE)
SILENCE_PATTERN = re.compile(
    r"silence_(start|end): *([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)"
)


class AudioError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Probe:
    duration: float | None
    audio_streams: int
    format_name: str | None


@dataclass(frozen=True)
class PartPlan:
    index: int
    start: float
    end: float
    speech_ratio: float

    @property
    def length(self) -> float:
        return round(self.end - self.start, 3)


def _argument(path: Path) -> str:
    return str(path.absolute())


def _seconds(seconds: float) -> str:
    return f"{seconds:.3f}"


def _first_line(stderr: bytes) -> str:
    for line in stderr.decode("utf-8", "replace").splitlines():
        if line.strip():
            return line.strip()[:STDERR_LOG_CHARS]
    return "(no output)"


def discard(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)


async def _stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
    with contextlib.suppress(TimeoutError, OSError):
        await asyncio.wait_for(process.communicate(), KILL_WAIT_S)


async def _run(
    program: str, arguments: Sequence[str], timeout: float = FFMPEG_TIMEOUT_S
) -> tuple[int | None, bytes, bytes]:
    try:
        process = await asyncio.create_subprocess_exec(
            program,
            *arguments,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        raise AudioError(NOT_FOUND.format(program=program)) from None
    except OSError as exc:
        logger.error("Starting %s failed: %s", program, exc)
        raise AudioError(f"{program} could not be started.") from None
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError:
        await _stop(process)
        logger.error("%s was killed after %g seconds", program, timeout)
        raise AudioError(f"{program} did not finish within {timeout:g} seconds.") from None
    except BaseException:
        await _stop(process)
        raise
    return process.returncode, stdout, stderr


async def _ffmpeg(arguments: Sequence[str]) -> tuple[int | None, bytes, bytes]:
    return await _run(FFMPEG, ["-nostdin", "-hide_banner", *arguments])


def _failure(program: str, code: int | None, stderr: bytes, message: str) -> AudioError:
    logger.warning("%s exited with code %s: %s", program, code, _first_line(stderr))
    return AudioError(message)


async def _convert(arguments: Sequence[str], destination: Path, message: str) -> None:
    try:
        code, _, stderr = await _ffmpeg(arguments)
    except BaseException:
        discard(destination)
        raise
    if code != 0:
        discard(destination)
        raise _failure(FFMPEG, code, stderr, message)


async def ffmpeg_version() -> str:
    code, stdout, stderr = await _ffmpeg(["-version"])
    if code != 0:
        raise _failure(FFMPEG, code, stderr, "ffmpeg -version failed.")
    match = VERSION_PATTERN.search(stdout.decode("utf-8", "replace"))
    if match is None:
        raise AudioError("ffmpeg -version did not report a version number.")
    code, _, stderr = await _run(FFPROBE, ["-version"])
    if code != 0:
        raise _failure(FFPROBE, code, stderr, "ffprobe -version failed.")
    return match.group(1)


def _duration(value: object) -> float | None:
    if not isinstance(value, str | int | float):
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


async def probe(path: Path, timeout: float = FFMPEG_TIMEOUT_S) -> Probe:
    code, stdout, stderr = await _run(
        FFPROBE,
        ["-v", "error", *INPUT_GUARD, "-show_format", "-show_streams", "-of", "json"]
        + [_argument(path)],
        timeout,
    )
    if code != 0:
        raise _failure(FFPROBE, code, stderr, "ffprobe could not read the file.")
    try:
        data = json.loads(stdout)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise AudioError("ffprobe printed output that is not valid JSON.")
    streams = [stream for stream in data.get("streams") or () if isinstance(stream, dict)]
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    first: dict[str, Any] = audio[0] if audio else {}
    container = data.get("format") if isinstance(data.get("format"), dict) else {}
    duration = _duration(first.get("duration"))
    if duration is None:
        duration = _duration(container.get("duration"))
    name = container.get("format_name")
    return Probe(
        duration=duration,
        audio_streams=len(audio),
        format_name=name if isinstance(name, str) and name else None,
    )


async def normalize(source: Path, destination: Path, *, max_seconds: float) -> None:
    """The first audio stream as mono 16 kHz FLAC on the file's timeline, without tags."""
    started = time.monotonic()
    await _convert(
        ["-loglevel", "error", "-y", *INPUT_GUARD, "-i", _argument(source)]
        + ["-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1"]
        + ["-af", TIMELINE_FILTER, "-t", _seconds(max_seconds + 1)]
        + ["-ac", "1", "-ar", str(SAMPLE_RATE), "-sample_fmt", "s16"]
        + ["-c:a", "flac", "-compression_level", "5", "-f", "flac", _argument(destination)],
        destination,
        "ffmpeg could not convert the recording.",
    )
    logger.info("Normalized the recording in %.1f seconds", time.monotonic() - started)


def _parse_silences(text: str) -> tuple[list[tuple[float, float]], float | None]:
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for kind, raw in SILENCE_PATTERN.findall(text):
        value = float(raw)
        if not math.isfinite(value):
            continue
        value = max(value, 0.0)
        if kind == "start":
            if start is None:
                start = value
        elif start is not None:
            if value > start:
                silences.append((start, value))
            start = None
    return silences, start


async def detect_silence(path: Path, duration: float) -> list[tuple[float, float]]:
    code, _, stderr = await _ffmpeg(
        [*INPUT_GUARD, "-i", _argument(path), "-af", SILENCE_FILTER, "-f", "null", "-"]
    )
    if code != 0:
        raise _failure(FFMPEG, code, stderr, "ffmpeg could not analyze the recording.")
    silences, open_start = _parse_silences(stderr.decode("utf-8", "replace"))
    if open_start is not None and duration > open_start:
        silences.append((open_start, duration))
    return silences


async def extract_part(source: Path, destination: Path, *, start: float, length: float) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    await _convert(
        ["-loglevel", "error", "-y", "-ss", _seconds(start), *INPUT_GUARD]
        + ["-i", _argument(source), "-t", _seconds(length)]
        + ["-c:a", "flac", "-f", "flac", _argument(destination)],
        destination,
        "ffmpeg could not extract a part of the recording.",
    )


def _milliseconds(seconds: float) -> int:
    return round(seconds * 1000)


def _clip(seconds: float, limit: float) -> float:
    return min(max(seconds, 0.0), limit)


def _merge_silences(silences: Sequence[tuple[float, float]], total: int) -> list[tuple[int, int]]:
    limit = total / 1000
    clipped = sorted(
        (_milliseconds(_clip(start, limit)), _milliseconds(_clip(end, limit)))
        for start, end in silences
        if not (math.isnan(start) or math.isnan(end))
    )
    merged: list[tuple[int, int]] = []
    for start, end in clipped:
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _next_cut(gaps: Sequence[tuple[int, int]], cursor: int, target: int, window: int) -> int:
    high = cursor + target
    low = max(high - window, cursor + 1)
    cut = high
    longest = -1
    for start, end in gaps:
        doubled_midpoint = start + end
        if doubled_midpoint < 2 * low:
            continue
        if doubled_midpoint > 2 * high:
            break
        if end - start >= longest:
            longest = end - start
            cut = doubled_midpoint // 2
    return cut


def _speech_ratio(gaps: Sequence[tuple[int, int]], start: int, end: int) -> float:
    length = end - start
    if length <= 0:
        return 0.0
    silent = sum(max(0, min(gap_end, end) - max(gap_start, start)) for gap_start, gap_end in gaps)
    return round(min(max(1 - silent / length, 0.0), 1.0), 3)


def plan_parts(
    duration: float,
    silences: Sequence[tuple[float, float]],
    *,
    target: float,
    window: float = WINDOW_S,
    min_part: float = MIN_PART_S,
    hard_limit: float = HARD_LIMIT_S,
) -> list[PartPlan]:
    """Parts of at most target seconds, each cut in the middle of the longest silence of the
    window before the target; a last part shorter than min_part joins the one before it while
    that stays within hard_limit."""
    if not (math.isfinite(duration) and duration > 0):
        raise ValueError("Duration must be a positive number of seconds.")
    if not (math.isfinite(target) and _milliseconds(target) >= 1):
        raise ValueError("Target must be at least one millisecond.")
    total = _milliseconds(duration)
    target_ms = _milliseconds(target)
    window_ms = _milliseconds(_clip(window, target))
    gaps = _merge_silences(silences, total)

    cuts: list[int] = []
    cursor = 0
    while total - cursor > target_ms:
        cursor = _next_cut(gaps, cursor, target_ms, window_ms)
        cuts.append(cursor)

    if cuts and (total - cuts[-1]) / 1000 < min_part:
        previous = cuts[-2] if len(cuts) > 1 else 0
        if (total - previous) / 1000 <= hard_limit:
            cuts.pop()

    return [
        PartPlan(
            index=index,
            start=start / 1000,
            end=end / 1000,
            speech_ratio=_speech_ratio(gaps, start, end),
        )
        for index, (start, end) in enumerate(pairwise([0, *cuts, total]))
    ]
