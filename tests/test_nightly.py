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


class FakePublisher:
    def __init__(self, error=None):
        self.error = error

    def publish(self, now):
        if self.error:
            raise self.error
        return ["zamanlandı"]


def nightly(store, tmp_path, results, publisher=None):
    return Nightly(store, FakePipeline(results), tmp_path / "shorts", publisher)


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


def test_clips_are_published_even_when_a_video_fails(store, tmp_path):
    store.add_video("a")
    report = nightly(store, tmp_path, {"a": OSError("x")}, FakePublisher()).run()
    assert "x" in report[0] and report[-1] == "zamanlandı"


def test_publishing_error_is_reported(store, tmp_path):
    publisher = FakePublisher(RuntimeError("HTTP 401"))
    store.add_video("a")
    report = nightly(store, tmp_path, {"a": ["bir"]}, publisher).run()
    assert "HTTP 401" in report[-1]
    assert len(store.waiting_clips()) == 1


def test_clips_wait_without_a_publisher(store, tmp_path):
    store.add_video("a")
    nightly(store, tmp_path, {"a": ["bir"]}).run()
    assert len(store.waiting_clips()) == 1
