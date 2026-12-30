"""Transcribes one recording straight through Gemini, without the service: converts it, cuts it
into parts of --chunk-seconds and prints per part how many requests, prompt tokens per second of
audio, characters and seconds it took. For the first check against the real API and for choosing
CHUNK_SECONDS. Reads GEMINI_API_KEY like the service, from the environment or .env.

Usage: .venv/bin/python scripts/try_gemini.py <recording> [--chunk-seconds 3000]
           [--language de-DE] [--output transcript.txt]
"""

import argparse
import asyncio
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import audio, gemini  # noqa: E402
from app.config import settings  # noqa: E402


async def main(arguments: argparse.Namespace) -> None:
    languages = tuple(code for code in arguments.language.split(",") if code)
    http = gemini.new_client(settings.gemini_timeout_s)
    client = gemini.Gemini(
        http,
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        timeout_s=settings.gemini_timeout_s,
    )
    texts = []
    try:
        await _transcribe(arguments, client, languages, texts)
    finally:
        await http.aclose()
    arguments.output.write_text("\n\n".join(text for text in texts if text), encoding="utf-8")
    print(f"Wrote {arguments.output}")


async def _transcribe(
    arguments: argparse.Namespace,
    client: gemini.Gemini,
    languages: tuple[str, ...],
    texts: list[str],
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        flac = Path(folder) / "audio.flac"
        await audio.normalize(arguments.recording, flac, max_seconds=settings.max_audio_seconds)
        duration = (await audio.probe(flac)).duration or 0.0
        silences = await audio.detect_silence(flac, duration)
        plans = audio.plan_parts(duration, silences, target=arguments.chunk_seconds)
        print(f"{duration:.0f} seconds of audio in {len(plans)} part{'s' * (len(plans) != 1)}")
        for plan in plans:
            path = Path(folder) / f"part-{plan.index:03d}.flac"
            await audio.extract_part(flac, path, start=plan.start, length=plan.length)
            started = time.monotonic()
            result = await client.transcribe(
                gemini.Part(
                    path, f"try-{plan.index:03d}", plan.length, plan.speech_ratio, languages
                )
            )
            texts.append(result.text)
            print(
                f"part {plan.index + 1}: {plan.length:.0f} s, requests {result.requests}, "
                f"prompt tokens per second {result.first_prompt_tokens / plan.length:.1f}, "
                f"output tokens {result.output_tokens}, {len(result.text)} characters, "
                f"{time.monotonic() - started:.0f} s; ends with: …{result.text[-80:]!r}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recording", type=Path)
    parser.add_argument("--chunk-seconds", type=float, default=settings.chunk_seconds)
    parser.add_argument("--language", default="")
    parser.add_argument("--output", type=Path, default=Path("transcript.txt"))
    arguments = parser.parse_args()
    if not arguments.recording.is_file():
        parser.error(f"{arguments.recording} is no file. Give the path of a recording.")
    try:
        asyncio.run(main(arguments))
    except (audio.AudioError, gemini.GeminiError) as error:
        sys.exit(f"try_gemini: {error.message}")
    except RuntimeError as error:
        sys.exit(f"try_gemini: {error}")
