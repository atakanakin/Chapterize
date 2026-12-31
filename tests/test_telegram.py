"""Runs the Telegram bot against a local stand-in for the Bot API."""

import json

import pytest

from chapterize.http import HttpError
from chapterize.sources.telegram import TelegramBot, TelegramInbox
from chapterize.store import Store

ME = "42"
LINK = "https://youtu.be/8XQIrFtAZ0k"


class TelegramStub:
    def __init__(self):
        self.updates = []
        self.sent = []
        self.fail_sending = False

    def receive(self, text, chat=42, **extra):
        message = {"chat": {"id": chat}, "text": text, **extra}
        self.updates.append({"update_id": 100 + len(self.updates), "message": message})

    def answer(self, path, headers, body):
        request = json.loads(body)
        if not path.startswith("/bottoken/"):
            return 401, {"ok": False, "description": "Unauthorized"}
        if path.endswith("/getUpdates"):
            # Telegram forgets the updates before the offset, and sends a few at a time.
            waiting = [u for u in self.updates if u["update_id"] >= request["offset"]]
            self.updates = waiting
            return 200, {"ok": True, "result": waiting[:2]}
        if self.fail_sending:
            return 500, {}
        self.sent.append((request["chat_id"], request["text"]))
        return 200, {"ok": True, "result": {}}


@pytest.fixture
def telegram(serve):
    stub = TelegramStub()
    stub.url = serve(stub.answer)
    return stub


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "s.db")


def collect(telegram, store, chat_id=ME):
    return TelegramInbox(TelegramBot("token", chat_id, telegram.url), store).collect()


def queued(store):
    return [video.id for video in store.pending_videos()]


def test_links_are_queued_and_confirmed(telegram, store):
    telegram.receive(f"şuna bak {LINK} ve youtu.be/9bgHBcUaQZ4")
    collect(telegram, store)
    assert queued(store) == ["8XQIrFtAZ0k", "9bgHBcUaQZ4"]
    [(chat, text)] = telegram.sent
    assert chat == ME and "2 video" in text


def test_every_message_is_read_once(telegram, store):
    for i in range(5):
        telegram.receive(f"https://youtu.be/video00000{i}")
    collect(telegram, store)
    assert len(queued(store)) == len(telegram.sent) == 5
    collect(telegram, store)
    assert len(telegram.sent) == 5


def test_link_behind_a_word_or_under_a_photo_is_found(telegram, store):
    telegram.receive("bu", entities=[{"type": "text_link", "url": LINK}])
    telegram.receive(None, caption="youtu.be/9bgHBcUaQZ4")
    collect(telegram, store)
    assert queued(store) == ["8XQIrFtAZ0k", "9bgHBcUaQZ4"]


def test_strangers_are_ignored(telegram, store):
    telegram.receive(LINK, chat=666)
    collect(telegram, store)
    assert queued(store) == [] and telegram.sent == []


def test_known_video_and_missing_link_get_an_answer(telegram, store):
    store.add_video("8XQIrFtAZ0k")
    telegram.receive(LINK)
    telegram.receive("merhaba")
    collect(telegram, store)
    assert "zaten" in telegram.sent[0][1]
    assert "link" in telegram.sent[1][1]


def test_failed_answer_loses_no_video(telegram, store):
    telegram.fail_sending = True
    telegram.receive(LINK)
    collect(telegram, store)
    assert queued(store) == ["8XQIrFtAZ0k"]


def test_chat_ids_are_shown_until_one_is_set_and_messages_are_kept(telegram, store):
    telegram.receive(LINK)
    assert "42" in collect(telegram, store, chat_id=None)[0]
    assert queued(store) == []
    collect(telegram, store)
    assert queued(store) == ["8XQIrFtAZ0k"]


def test_long_report_is_split_between_lines(telegram):
    lines = [f"{i} " + "a" * 100 for i in range(100)]
    TelegramBot("token", ME, telegram.url).send("\n".join(lines))
    assert all(len(text) <= 4096 for _, text in telegram.sent)
    assert "\n".join(text for _, text in telegram.sent).split("\n") == lines


def test_error_does_not_show_the_token(telegram):
    with pytest.raises(HttpError, match="401") as error:
        TelegramBot("secret", ME, telegram.url).send("a")
    assert "secret" not in str(error.value)
