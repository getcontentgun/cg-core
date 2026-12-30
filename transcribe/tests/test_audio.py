import pytest

from app import audio
from app.audio import AudioError, PartPlan, plan_parts
from tests.conftest import write_wav


def spans(plans):
    return [(plan.start, plan.end) for plan in plans]


def test_a_recording_up_to_the_target_is_one_part():
    assert plan_parts(2999.0, [], target=3000) == [PartPlan(0, 0.0, 2999.0, 1.0)]


def test_four_hours_without_silence_are_five_parts_of_at_most_the_target():
    plans = plan_parts(4 * 3600.0, [], target=3000)
    assert spans(plans) == [
        (0.0, 3000.0),
        (3000.0, 6000.0),
        (6000.0, 9000.0),
        (9000.0, 12000.0),
        (12000.0, 14400.0),
    ]


def test_a_cut_lies_in_the_middle_of_the_longest_silence_of_the_window():
    silences = [(2850.0, 2854.0), (2900.0, 2910.0), (2960.0, 2966.0)]
    assert spans(plan_parts(5000.0, silences, target=3000)) == [(0.0, 2905.0), (2905.0, 5000.0)]


def test_a_silence_before_the_window_is_not_used():
    assert spans(plan_parts(5000.0, [(2700.0, 2800.0)], target=3000)) == [
        (0.0, 3000.0),
        (3000.0, 5000.0),
    ]


def test_a_short_tail_joins_the_part_before_it():
    assert spans(plan_parts(3030.0, [], target=3000)) == [(0.0, 3030.0)]


def test_a_tail_stays_apart_when_joining_would_pass_the_hard_limit():
    assert spans(plan_parts(3560.0, [], target=3520)) == [(0.0, 3520.0), (3520.0, 3560.0)]


def test_the_speech_ratio_counts_what_is_not_silent():
    [plan] = plan_parts(100.0, [(0.0, 25.0), (50.0, 75.0)], target=3000)
    assert plan.speech_ratio == 0.5


def test_silences_from_ffmpeg_are_parsed_and_an_open_one_ends_with_the_recording():
    text = "silence_start: 1.5\nsilence_end: 2.75 | silence_duration: 1.25\nsilence_start: 9"
    silences, open_start = audio._parse_silences(text)
    assert silences == [(1.5, 2.75)]
    assert open_start == 9.0


@pytest.mark.requires_ffmpeg
async def test_probe_reads_a_wav(tmp_path):
    probe = await audio.probe(write_wav(tmp_path / "a.wav", (2.0,)))
    assert probe.audio_streams == 1
    assert probe.duration == pytest.approx(2.0, abs=0.01)


@pytest.mark.requires_ffmpeg
@pytest.mark.parametrize(
    "content",
    [
        "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nfile:///etc/hosts\n#EXT-X-ENDLIST\n",
        "ffconcat version 1.0\nfile '/etc/hosts'\n",
        "This is no recording.",
    ],
    ids=["hls", "concat", "text"],
)
async def test_probe_refuses_playlists_and_text(tmp_path, content):
    path = tmp_path / "upload"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(AudioError):
        await audio.probe(path)


@pytest.mark.requires_ffmpeg
async def test_a_recording_is_normalized_measured_and_cut(tmp_path):
    source = write_wav(tmp_path / "a.wav", (2.0, 2.0, 2.0))
    flac = tmp_path / "audio.flac"
    await audio.normalize(source, flac, max_seconds=60)
    duration = (await audio.probe(flac)).duration
    assert duration == pytest.approx(6.0, abs=0.05)
    silences = await audio.detect_silence(flac, duration)
    assert len(silences) == 1
    start, end = silences[0]
    assert start == pytest.approx(2.0, abs=0.1)
    assert end == pytest.approx(4.0, abs=0.1)
    part = tmp_path / "parts" / "part-000.flac"
    await audio.extract_part(flac, part, start=1.0, length=3.0)
    assert (await audio.probe(part)).duration == pytest.approx(3.0, abs=0.05)
