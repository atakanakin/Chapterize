import pytest

from chapterize.models import Short
from chapterize.nightly import Nightly
from chapterize.store import Store


class FakePipeline:
    """Writes one short per title, or raises the error, for each video id."""

    def __init__(self, results):
        self.results = results

    def run(self, source, output_dir):
        result = self.results[source.id]
        if isinstance(result, Exception):
            raise result
        output_dir.mkdir(parents=True)
        shorts = [Short(t, output_dir / f"{i}.mp4") for i, t in enumerate(result)]
        for short in shorts:
            short.path.write_bytes(b"video")
        return shorts


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "s.db")


def nightly(store, tmp_path, results):
    return Nightly(store, FakePipeline(results), tmp_path / "shorts")


def test_queued_videos_become_waiting_clips(store, tmp_path):
    store.add_video("a")
    store.add_video("b")
    nightly(store, tmp_path, {"a": ["bir", "iki"], "b": ["üç"]}).process_queue()
    clips = store.waiting_clips()
    assert [c.title for c in clips] == ["bir", "iki", "üç"]
    assert all(c.path.is_file() for c in clips)
    assert store.pending_videos() == []


def test_failing_video_stays_queued_and_does_not_stop_the_next(store, tmp_path):
    store.add_video("a")
    store.add_video("b")
    results = {"a": RuntimeError("bot check"), "b": ["bir"]}
    report = nightly(store, tmp_path, results).process_queue()
    assert [v.id for v in store.pending_videos()] == ["a"]
    assert [c.title for c in store.waiting_clips()] == ["bir"]
    assert any("bot check" in line for line in report)


def test_leftovers_of_an_interrupted_run_are_replaced(store, tmp_path):
    store.add_video("a")
    leftover = tmp_path / "shorts" / "a" / "9.mp4"
    leftover.parent.mkdir(parents=True)
    leftover.touch()
    nightly(store, tmp_path, {"a": ["bir"]}).process_queue()
    assert [p.name for p in leftover.parent.iterdir()] == ["0.mp4"]


def test_empty_queue_has_nothing_to_report(store, tmp_path):
    assert nightly(store, tmp_path, {}).process_queue() == []
