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


def nightly(store, tmp_path, results, publisher=None, **options):
    pipeline = FakePipeline(results)
    return Nightly(store, pipeline, tmp_path / "shorts", publisher, **options)


class FakeTelegram:
    """Both the bot and its inbox."""

    def __init__(self, store, error=None):
        self.store = store
        self.error = error
        self.sent = []

    def collect(self):
        if self.error:
            raise self.error
        self.store.add_video("a")
        return ["sıraya alındı"]

    def send(self, text):
        self.sent.append(text)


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


def test_links_sent_today_are_processed_and_reported_tonight(store, tmp_path):
    telegram = FakeTelegram(store)
    run = nightly(store, tmp_path, {"a": ["bir"]}, inbox=telegram, bot=telegram)
    report = run.run()
    assert [c.title for c in store.waiting_clips()] == ["bir"]
    assert telegram.sent == ["\n".join(report)]


def test_quiet_night_sends_no_message(store, tmp_path):
    telegram = FakeTelegram(store)
    nightly(store, tmp_path, {}, bot=telegram).run()
    assert telegram.sent == []


def test_unreachable_telegram_does_not_stop_the_queue(store, tmp_path):
    store.add_video("b")
    telegram = FakeTelegram(store, error=OSError("no network"))
    report = nightly(store, tmp_path, {"b": ["bir"]}, inbox=telegram).run()
    assert "no network" in report[0]
    assert [c.title for c in store.waiting_clips()] == ["bir"]


def test_last_failure_says_that_the_video_is_given_up(store, tmp_path):
    store.add_video("a")
    run = nightly(store, tmp_path, {"a": OSError("x")})
    reports = [run.process_queue()[0] for _ in range(3)]
    assert ["vazgeçtim" in report for report in reports] == [False, False, True]
