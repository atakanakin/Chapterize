"""Runs the pipeline on a generated video, with stand-ins for the AI parts."""

import subprocess

import pytest
from imageio_ffmpeg import get_ffmpeg_exe

from chapterize.models import Clip, ClipNotes, Transcript, Word
from chapterize.pipeline import Pipeline
from chapterize.sources.local import LocalVideo


class Stub:
    """Answers every method call with the same result, or raises it."""

    def __init__(self, result):
        self._result = result

    def __getattr__(self, name):
        def answer(*args):
            if isinstance(self._result, Exception):
                raise self._result
            return self._result

        return answer


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "yayın.mp4"
    graph = ["-f", "lavfi", "-i", "color=blue:size=320x180:rate=10:duration=4"]
    tone = ["-f", "lavfi", "-i", "sine=duration=4"]
    cmd = [get_ffmpeg_exe(), "-v", "error", *graph, *tone, "-shortest", path]
    subprocess.run(cmd, check=True)
    return LocalVideo(path)


def pipeline(clips, notes=ClipNotes()):
    transcript = Transcript("tr", [Word("merhaba", 0.0, 1.0)])
    return Pipeline(Stub(transcript), Stub(clips), Stub(notes), Stub(None))


def test_every_clip_becomes_a_short(video, tmp_path):
    clips = [Clip("ilk", 0, 1, 0.9), Clip("ikinci", 1, 2, 0.8)]
    shorts = pipeline(clips).run(video, tmp_path / "out")
    assert [(s.title, s.path.name) for s in shorts] == [
        ("ilk", "yayın_1.mp4"),
        ("ikinci", "yayın_2.mp4"),
    ]
    assert all(s.path.stat().st_size for s in shorts)


def test_swear_words_are_masked_in_the_title(video, tmp_path):
    notes = ClipNotes(swear_words=frozenset(["siktir"]))
    shorts = pipeline([Clip("adam siktir dedi", 0, 1, 0.9)], notes).run(video, tmp_path)
    assert shorts[0].title == "adam s*ktir dedi"


def test_broken_clip_does_not_stop_the_others(video, tmp_path):
    clips = [Clip("bozuk", 1, 0, 0.9), Clip("sağlam", 1, 2, 0.8)]
    shorts = pipeline(clips).run(video, tmp_path / "out")
    assert [s.title for s in shorts] == ["sağlam"]
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["yayın_2.mp4"]


def test_error_is_raised_when_every_clip_is_broken(video, tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        pipeline([Clip("bozuk", 1, 0, 0.9)]).run(video, tmp_path / "out")


def test_short_is_made_when_nobody_could_listen_to_it(video, tmp_path, caplog):
    clips = [Clip("ilk", 0, 1, 0.9)]
    shorts = pipeline(clips, notes=RuntimeError("quota")).run(video, tmp_path / "out")
    assert len(shorts) == 1
    assert "quota" in caplog.text


def test_video_without_good_clips_gives_no_shorts(video, tmp_path):
    assert pipeline([]).run(video, tmp_path / "out") == []
