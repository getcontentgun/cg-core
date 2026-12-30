import asyncio
import json
import logging
import time

import pytest

from app.gemini import GeminiError
from app.routers import transcriptions
from app.store import STATUS_FILE, Job, Store
from app.tenants import Tenants
from tests.conftest import (
    API_KEY,
    INTERNAL_KEY,
    FakeTranscriber,
    key_hash,
    running,
    settings_for,
    write_tenants_file,
    write_wav,
)

pytestmark = pytest.mark.requires_ffmpeg

AUTH = {"Authorization": f"Bearer {API_KEY}"}


async def finished(client, job_id, headers=AUTH, path=None):
    for _ in range(500):
        response = await client.get(path or f"/v1/transcriptions/{job_id}", headers=headers)
        if response.status_code != 202:
            return response
        await asyncio.sleep(0.02)
    raise AssertionError("The transcription did not finish.")


async def upload(client, wav, headers=AUTH, query=""):
    return await client.post(
        f"/v1/transcriptions{query}", content=wav.read_bytes(), headers=headers
    )


async def test_a_recording_is_accepted_transcribed_and_fetched(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    wav = write_wav(tmp_path / "memo.wav", (3.0,))
    fake = FakeTranscriber()
    async with running(settings_for(tmp_path), fake) as client:
        accepted = await upload(client, wav, query="?language=de-DE")
        assert accepted.status_code == 202
        body = accepted.json()
        assert body["status"] == "processing"
        assert body["bytes"] == wav.stat().st_size
        assert body["audio_seconds"] == pytest.approx(3.0, abs=0.1)
        assert body["expires_at"] is None
        done = await finished(client, body["id"])
    assert done.status_code == 200
    result = done.json()
    assert result["status"] == "done"
    assert result["text"] == "Text of 000."
    assert (result["parts_done"], result["parts_total"]) == (1, 1)
    assert result["expires_at"].endswith("Z")
    assert fake.calls[0].language_codes == ("de-DE",)
    assert fake.calls[0].label == f"{body['id']}-000"
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("Transcribed"))
    assert line.startswith(f"Transcribed tenant=default id={body['id']} seconds=3 parts=1 ")
    assert "Text of" not in caplog.text
    assert not list((tmp_path / "data").rglob("*.flac"))
    assert not list((tmp_path / "data").rglob("upload"))


async def test_a_long_recording_is_cut_in_a_silence_and_joined_in_order(tmp_path):
    wav = write_wav(tmp_path / "meeting.wav", (2.0, 1.0, 5.0))
    fake = FakeTranscriber()
    config = settings_for(tmp_path)
    config.chunk_seconds = 3
    async with running(config, fake) as client:
        accepted = await upload(client, wav)
        done = (await finished(client, accepted.json()["id"])).json()
    assert done["parts_total"] == 2
    assert done["text"] == "Text of 000.\n\nText of 001."
    seconds = sorted(part.seconds for part in fake.calls)
    assert seconds == [pytest.approx(2.5, abs=0.15), pytest.approx(5.5, abs=0.15)]


async def test_a_part_is_retried_and_a_final_failure_fails_the_job(tmp_path):
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    fake = FakeTranscriber(
        errors=[
            GeminiError("Gemini is unavailable (HTTP 503).", retryable=True),
            GeminiError("Gemini rejected the API key (HTTP 403).", retryable=False),
        ]
    )
    async with running(settings_for(tmp_path), fake) as client:
        accepted = await upload(client, wav)
        done = await finished(client, accepted.json()["id"])
    assert done.json()["status"] == "failed"
    assert done.json()["error"] == "Gemini rejected the API key (HTTP 403)."
    assert "text" not in done.json()
    assert len(fake.calls) == 2


async def test_a_recording_that_is_no_audio_is_refused_at_once(tmp_path):
    async with running(settings_for(tmp_path)) as client:
        response = await client.post("/v1/transcriptions", content=b"no audio", headers=AUTH)
        empty = await client.post("/v1/transcriptions", content=b"", headers=AUTH)
    assert response.status_code == 415
    assert empty.status_code == 400
    assert not any((tmp_path / "data").rglob(STATUS_FILE))


async def test_a_recording_above_the_limits_is_refused(tmp_path):
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    config = settings_for(tmp_path, max_upload_bytes=1_048_576)
    config.max_audio_seconds = 1
    async with running(config) as client:
        too_long = await upload(client, wav)
        too_large = await client.post("/v1/transcriptions", content=bytes(1_048_577), headers=AUTH)
    assert too_long.status_code == 400
    assert "limit" in too_long.json()["error"]
    assert too_large.status_code == 413


async def test_without_a_key_or_with_a_wrong_one_the_answer_is_401(tmp_path):
    async with running(settings_for(tmp_path)) as client:
        none = await client.post("/v1/transcriptions", content=b"x")
        wrong = await client.get(
            "/v1/transcriptions/tr_" + "a" * 24, headers={"Authorization": "Bearer x"}
        )
    assert none.status_code == 401
    assert wrong.status_code == 401


async def test_a_tenant_without_the_switch_gets_403_on_every_route(tmp_path):
    path = write_tenants_file(
        tmp_path / "tenants.toml",
        {
            "acme": {"api_keys": [key_hash("acme-key")], "transcribe": True},
            "studio": {"api_keys": [key_hash("studio-key")]},
        },
    )
    tenants = Tenants(tenants_file=path, api_keys=(), internal_key=INTERNAL_KEY)
    config = settings_for(
        tmp_path, internal_key=INTERNAL_KEY, public_files_url="https://files.test"
    )
    studio = {"Authorization": "Bearer studio-key"}
    async with running(config, tenants=tenants) as client:
        answers = [
            await client.post("/v1/transcriptions", content=b"x", headers=studio),
            await client.post("/v1/transcriptions/uploads", headers=studio),
            await client.get("/v1/transcriptions/tr_" + "a" * 24, headers=studio),
            await client.delete("/v1/transcriptions/tr_" + "a" * 24, headers=studio),
            await client.post(
                "/v1/transcriptions/uploads",
                headers={
                    "Authorization": f"Bearer {INTERNAL_KEY}",
                    "X-Contentgun-Tenant": "studio",
                },
            ),
        ]
    assert {response.status_code for response in answers} == {403}
    assert answers[0].json() == {
        "ok": False,
        "error": "Transcription is not enabled for this tenant.",
    }


async def test_a_job_of_another_tenant_is_unknown(tmp_path):
    path = write_tenants_file(
        tmp_path / "tenants.toml",
        {
            "acme": {"api_keys": [key_hash("acme-key")], "transcribe": True},
            "studio": {"api_keys": [key_hash("studio-key")], "transcribe": True},
        },
    )
    tenants = Tenants(tenants_file=path, api_keys=(), internal_key="")
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    async with running(settings_for(tmp_path), tenants=tenants) as client:
        accepted = await upload(client, wav, headers={"Authorization": "Bearer acme-key"})
        job_id = accepted.json()["id"]
        await finished(client, job_id, headers={"Authorization": "Bearer acme-key"})
        foreign = await client.get(
            f"/v1/transcriptions/{job_id}", headers={"Authorization": "Bearer studio-key"}
        )
    assert foreign.status_code == 404


async def test_delete_cancels_a_running_job_and_removes_it(tmp_path):
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    fake = FakeTranscriber(hold=asyncio.Event())
    async with running(settings_for(tmp_path), fake) as client:
        job_id = (await upload(client, wav)).json()["id"]
        for _ in range(200):
            if fake.calls:
                break
            await asyncio.sleep(0.02)
        deleted = await client.delete(f"/v1/transcriptions/{job_id}", headers=AUTH)
        gone = await client.get(f"/v1/transcriptions/{job_id}", headers=AUTH)
        assert not client.app.state.runner.running("default", job_id)
    assert deleted.json() == {"ok": True}
    assert gone.status_code == 404
    assert not (tmp_path / "data" / "jobs" / "default" / job_id).exists()


async def test_a_signed_url_takes_one_recording_and_returns_its_transcript(tmp_path):
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    config = settings_for(
        tmp_path, internal_key=INTERNAL_KEY, public_files_url="https://files.test"
    )
    internal = {"Authorization": f"Bearer {INTERNAL_KEY}", "X-Contentgun-Tenant": "default"}
    async with running(config) as client:
        ticket = (
            await client.post("/v1/transcriptions/uploads?language=de-DE,en-US", headers=internal)
        ).json()
        assert ticket["max_bytes"] == config.max_upload_bytes
        assert ticket["max_seconds"] == config.max_audio_seconds
        url = ticket["upload_url"]
        assert url.startswith("https://files.test/t/default.")
        assert url.endswith("?language=de-DE,en-US")
        path = url.removeprefix("https://files.test")
        before = await client.get(path)
        put = await client.put(path, content=wav.read_bytes())
        again = await client.put(path, content=wav.read_bytes())
        done = await finished(client, None, headers={}, path=path)
        broken = await client.get(path.replace("default.", "acme.", 1))
    assert before.status_code == 404
    assert put.status_code == 202
    assert put.json()["id"] == ticket["id"]
    assert put.json()["language_codes"] == ["de-DE", "en-US"]
    assert again.status_code == 409
    assert done.json()["text"] == "Text of 000."
    assert broken.status_code == 403


async def test_an_expired_upload_url_takes_nothing(tmp_path, monkeypatch):
    config = settings_for(
        tmp_path, internal_key=INTERNAL_KEY, public_files_url="https://files.test"
    )
    internal = {"Authorization": f"Bearer {INTERNAL_KEY}", "X-Contentgun-Tenant": "default"}
    async with running(config) as client:
        url = (await client.post("/v1/transcriptions/uploads", headers=internal)).json()[
            "upload_url"
        ]
        later = int(time.time()) + 16 * 60
        monkeypatch.setattr(transcriptions, "now", lambda: later)
        response = await client.put(url.removeprefix("https://files.test"), content=b"x")
    assert response.status_code == 403
    assert "expired" in response.json()["error"]


async def test_without_internal_key_there_are_no_signed_urls(tmp_path):
    async with running(settings_for(tmp_path)) as client:
        response = await client.post("/v1/transcriptions/uploads", headers=AUTH)
    assert response.status_code == 501


async def test_a_busy_service_refuses_further_recordings(tmp_path):
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    fake = FakeTranscriber(hold=asyncio.Event())
    config = settings_for(tmp_path, max_jobs=1)
    async with running(config, fake) as client:
        first = await upload(client, wav)
        second = await upload(client, wav)
        fake.hold.set()
        await finished(client, first.json()["id"])
    assert first.status_code == 202
    assert second.status_code == 503


async def test_a_short_disk_refuses_recordings(tmp_path, monkeypatch):
    monkeypatch.setattr(Store, "free_bytes", lambda self: transcriptions.DISK_RESERVE_BYTES)
    wav = write_wav(tmp_path / "memo.wav", (2.0,))
    async with running(settings_for(tmp_path)) as client:
        response = await upload(client, wav)
    assert response.status_code == 503
    assert "disk space" in response.json()["error"]


async def test_language_codes_are_checked(tmp_path):
    async with running(settings_for(tmp_path)) as client:
        response = await client.post(
            "/v1/transcriptions?language=deutsch!", content=b"x", headers=AUTH
        )
    assert response.status_code == 400
    assert "BCP-47" in response.json()["error"]


def write_job(data_dir, **changes):
    job = Job(id="tr_" + "b" * 24, tenant="default", created_at=int(time.time()), bytes=10)
    for name, value in changes.items():
        setattr(job, name, value)
    folder = data_dir / "jobs" / "default" / job.id
    folder.mkdir(parents=True)
    (folder / STATUS_FILE).write_text(json.dumps(job.__dict__), encoding="utf-8")
    (folder / "audio.flac").write_bytes(b"audio")
    return folder


async def test_a_job_that_ran_when_the_service_stopped_fails_after_the_start(tmp_path):
    folder = write_job(tmp_path / "data")
    async with running(settings_for(tmp_path)) as client:
        response = await client.get(f"/v1/transcriptions/{folder.name}", headers=AUTH)
    assert response.json()["status"] == "failed"
    assert "restarted" in response.json()["error"]
    assert not (folder / "audio.flac").exists()


async def test_expired_jobs_and_folders_without_status_are_removed_at_the_start(tmp_path):
    expired = write_job(tmp_path / "data", status="done", expires_at=int(time.time()) - 1)
    stray = tmp_path / "data" / "jobs" / "default" / ("tr_" + "c" * 24)
    stray.mkdir()
    async with running(settings_for(tmp_path)) as client:
        response = await client.get(f"/v1/transcriptions/{expired.name}", headers=AUTH)
    assert response.status_code == 404
    assert not expired.exists()
    assert not stray.exists()


async def test_health_names_the_service_and_ffmpeg(tmp_path):
    async with running(settings_for(tmp_path)) as client:
        body = (await client.get("/health")).json()
    assert body["ok"] is True
    assert body["service"] == "contentgun-transcribe"
    assert body["ffmpeg"]
