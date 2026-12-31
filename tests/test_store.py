from datetime import datetime, timezone
from pathlib import Path

import pytest

from chapterize.models import Short
from chapterize.store import MAX_ATTEMPTS, Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "home" / "chapterize.db")


def pending(store):
    return [video.id for video in store.pending_videos()]


def test_videos_wait_in_the_order_they_were_added(store):
    assert store.add_video("b") and store.add_video("a")
    assert pending(store) == ["b", "a"]


def test_queue_survives_a_restart(tmp_path):
    Store(tmp_path / "s.db").add_video("a")
    assert pending(Store(tmp_path / "s.db")) == ["a"]


def test_video_is_queued_only_once_even_after_it_is_done(store):
    store.add_video("a")
    assert not store.add_video("a")
    store.finish_video("a", [])
    assert not store.add_video("a")
    assert pending(store) == []


def test_video_is_given_up_after_the_last_attempt(store):
    store.add_video("a")
    for _ in range(MAX_ATTEMPTS):
        assert pending(store) == ["a"]
        store.start_attempt("a")
    assert pending(store) == []


def test_sending_a_given_up_video_again_gives_it_new_attempts(store):
    store.add_video("a")
    for _ in range(MAX_ATTEMPTS):
        store.start_attempt("a")
    assert store.add_video("a")
    assert pending(store) == ["a"]


def test_shorts_of_a_finished_video_wait_to_be_published(store):
    store.add_video("a")
    store.finish_video("a", [Short("bir", Path("/1.mp4")), Short("iki", Path("/2.mp4"))])
    clips = store.waiting_clips()
    assert [(c.title, c.path, c.due_at) for c in clips] == [
        ("bir", Path("/1.mp4"), None),
        ("iki", Path("/2.mp4"), None),
    ]
    store.finish_clip(clips[0].id)
    assert [c.title for c in store.waiting_clips()] == ["iki"]


def test_schedule_and_posts_of_a_clip_are_remembered(store):
    store.add_video("a")
    store.finish_video("a", [Short("bir", Path("/1.mp4"))])
    clip = store.waiting_clips()[0]
    assert store.last_due() is None

    due = datetime(2027, 1, 1, 12, 30, tzinfo=timezone.utc)
    store.set_due(clip.id, due)
    store.add_post(clip.id, "youtube", "post1")
    store.add_post(clip.id, "tiktok", error="title is too long")

    assert store.last_due() == store.waiting_clips()[0].due_at == due
    assert store.handled_channels(clip.id) == {"youtube", "tiktok"}


def test_state_is_kept(store):
    assert store.get("offset") is None
    store.set("offset", "5")
    store.set("offset", "6")
    assert store.get("offset") == "6"
