"""Runs the Buffer client and the publisher against a local stand-in for Buffer."""

import base64
import json
from datetime import datetime, timedelta, timezone

import pytest

from chapterize.models import Short
from chapterize.publishing.buffer import BufferClient, BufferError
from chapterize.publishing.publisher import Publisher
from chapterize.publishing.schedule import Scheduler, parse_windows
from chapterize.store import Store

NOW = datetime(2027, 1, 1, 3, tzinfo=timezone.utc)


def channel(id, service="tiktok", **flags):
    state = {"isDisconnected": False, "isLocked": False, "isQueuePaused": False}
    return {"id": id, "displayName": id, "name": id, "service": service, **state, **flags}


class BufferStub:
    def __init__(self):
        self.channels = [channel("yt", "youtube"), channel("ig", "instagram"), channel("tt")]
        self.posts = []
        self.uploads = []
        self.limit = 10
        self.failures = {}  # Channel id: error type, or an HTTP status

    def answer(self, path, headers, body):
        if headers["Authorization"] != "Bearer key":
            return 401, {"error": "Unauthorized"}
        if path == "/uploads":
            pairs = (item.split() for item in headers["Upload-Metadata"].split(","))
            metadata = {k: base64.b64decode(v).decode() for k, v in pairs}
            assert headers["Tus-Resumable"] == "1.0.0"
            assert headers["Content-Type"] == "application/offset+octet-stream"
            assert int(headers["Upload-Length"]) == len(body)
            self.uploads.append((metadata, body))
            return 201, {"id": f"asset{len(self.uploads)}", "status": "ready"}
        request = json.loads(body)
        query, variables = request["query"], request.get("variables", {})
        if "createPost" in query:
            return self.create(variables["input"])
        if "posts(" in query:
            return 200, {"data": {"posts": self.page(variables)}}
        if "channels(" in query:
            return 200, {"data": {"channels": self.channels}}
        organization = {"id": "org", "limits": {"scheduledPosts": self.limit}}
        return 200, {"data": {"account": {"organizations": [organization]}}}

    def create(self, post):
        failure = self.failures.get(post["channelId"])
        if isinstance(failure, int):
            return failure, {}
        if failure:
            reply = {"__typename": failure, "message": f"{failure} happened"}
        else:
            self.posts.append({"id": f"post{len(self.posts)}", "status": "scheduled", **post})
            reply = {"__typename": "PostActionSuccess", "post": {"id": self.posts[-1]["id"]}}
        return 200, {"data": {"createPost": reply}}

    def page(self, variables):
        # Two posts a page, to see that the client asks for the next ones.
        start = int(variables.get("after") or 0)
        nodes = [
            {k: p[k] for k in ("id", "status", "dueAt", "channelId")} for p in self.posts
        ]
        return {
            "edges": [{"node": node} for node in nodes[start : start + 2]],
            "pageInfo": {"hasNextPage": start + 2 < len(nodes), "endCursor": str(start + 2)},
        }

    def schedule(self, channel_id, due):
        post = {"id": "own", "status": "scheduled", "channelId": channel_id}
        self.posts.append({**post, "dueAt": due.strftime("%Y-%m-%dT%H:%M:%S.000Z")})


@pytest.fixture
def buffer(serve):
    stub = BufferStub()
    stub.url = serve(stub.answer)
    return stub


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "s.db")


def add_clips(store, tmp_path, *titles):
    folder = tmp_path / "shorts" / "video"
    folder.mkdir(parents=True)
    shorts = [Short(title, folder / f"{i}.mp4") for i, title in enumerate(titles)]
    for short in shorts:
        short.path.write_bytes(short.title.encode())
    store.add_video("video")
    store.finish_video("video", shorts)
    return [short.path for short in shorts]


def publisher(buffer, store, key="key", zone=timezone.utc):
    client = BufferClient(key, buffer.url, f"{buffer.url}/uploads", retry_wait=0)
    scheduler = Scheduler(parse_windows("12:00-15:00,18:00-22:00"), zone)
    return Publisher(client, store, scheduler, category_id="24")


def test_clip_is_uploaded_once_and_scheduled_on_every_channel(buffer, store, tmp_path):
    [path] = add_clips(store, tmp_path, "köpeğe maaş bağlamış")
    report = publisher(buffer, store).publish(NOW)

    [(metadata, data)] = buffer.uploads
    assert metadata == {"filename": "0.mp4", "organizationId": "org"}
    assert data == "köpeğe maaş bağlamış".encode()
    assert [p["channelId"] for p in buffer.posts] == ["yt", "ig", "tt"]
    assert len({p["dueAt"] for p in buffer.posts}) == 1
    for post in buffer.posts:
        assert post["text"] == "köpeğe maaş bağlamış"
        assert post["assets"] == [{"video": {"id": "asset1"}}]
        assert (post["mode"], post["schedulingType"]) == ("customScheduled", "automatic")
        assert "2027-01-01T12:00" <= post["dueAt"] < "2027-01-01T15:00"
    assert "köpeğe maaş bağlamış" in report[0]
    assert store.waiting_clips() == []
    assert not path.parent.exists()


def test_each_network_gets_what_it_requires(buffer, store, tmp_path):
    add_clips(store, tmp_path, "<b> " + "a" * 120)
    publisher(buffer, store).publish(NOW)
    youtube, instagram, tiktok = (p.get("metadata") for p in buffer.posts)
    assert youtube["youtube"]["categoryId"] == "24"
    assert youtube["youtube"]["type"] == "short"
    title = youtube["youtube"]["title"]
    assert len(title) <= 100 and not set("<>") & set(title)
    assert instagram == {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    assert tiktok is None


def test_clips_follow_the_latest_scheduled_post(buffer, store, tmp_path):
    for day in (2, 5, 3):
        buffer.schedule("tt", NOW + timedelta(days=day, hours=10))  # 13:00
    add_clips(store, tmp_path, "bir", "iki")
    publisher(buffer, store).publish(NOW)
    dues = sorted({p["dueAt"] for p in buffer.posts if p["id"] != "own"})
    assert "2027-01-06T18:00" <= dues[0] < "2027-01-06T22:00"
    assert "2027-01-07T12:00" <= dues[1] < "2027-01-07T15:00"


def test_clips_wait_when_a_channel_is_full(buffer, store, tmp_path):
    buffer.limit = 2
    buffer.schedule("ig", NOW + timedelta(hours=10))
    add_clips(store, tmp_path, "bir", "iki")
    report = publisher(buffer, store).publish(NOW)
    assert [c.title for c in store.waiting_clips()] == ["iki"]
    assert len(buffer.uploads) == 1
    assert "1 klip" in report[-1]


def test_unusable_channels_are_skipped_and_reported(buffer, store, tmp_path):
    buffer.channels[0]["isDisconnected"] = True
    add_clips(store, tmp_path, "bir")
    report = publisher(buffer, store).publish(NOW)
    assert [p["channelId"] for p in buffer.posts] == ["ig", "tt"]
    assert any("yt" in line for line in report)
    assert store.waiting_clips() == []


def test_nothing_is_uploaded_without_a_usable_channel(buffer, store, tmp_path):
    buffer.channels = []
    [path] = add_clips(store, tmp_path, "bir")
    assert publisher(buffer, store).publish(NOW)
    assert buffer.uploads == [] and path.exists()


def test_refused_post_is_reported_and_not_sent_again(buffer, store, tmp_path):
    buffer.failures["ig"] = "InvalidInputError"
    add_clips(store, tmp_path, "bir")
    report = publisher(buffer, store).publish(NOW)
    assert any("InvalidInputError happened" in line for line in report)
    assert store.waiting_clips() == []


@pytest.mark.parametrize("failure", [500, "UnexpectedError", "LimitReachedError"])
def test_failed_channel_is_retried_at_the_same_time(buffer, store, tmp_path, failure):
    buffer.failures["ig"] = failure
    [path] = add_clips(store, tmp_path, "bir")
    publisher(buffer, store).publish(NOW)
    assert path.exists()

    buffer.failures.clear()
    publisher(buffer, store).publish(NOW + timedelta(hours=1))
    assert sorted(p["channelId"] for p in buffer.posts) == ["ig", "tt", "yt"]
    assert len({p["dueAt"] for p in buffer.posts}) == 1
    assert store.waiting_clips() == [] and not path.exists()


def test_report_has_local_times_also_for_retries(buffer, store, tmp_path):
    zone = timezone(timedelta(hours=9))
    buffer.failures["ig"] = 500
    add_clips(store, tmp_path, "bir")
    first = publisher(buffer, store, zone=zone).publish(NOW)
    buffer.failures.clear()
    second = publisher(buffer, store, zone=zone).publish(NOW)
    # The run starts at 12:00 local time, in the window that ends at 15:00.
    assert "📅 01.01 12:00" < first[0] < "📅 01.01 15:00"
    assert second[0].split(" bir")[0] == first[0].split(" bir")[0]


def test_post_whose_answer_was_lost_is_not_sent_twice(buffer, store, tmp_path):
    buffer.failures["ig"] = 500
    add_clips(store, tmp_path, "bir")
    publisher(buffer, store).publish(NOW)
    buffer.failures.clear()
    buffer.schedule("ig", store.waiting_clips()[0].due_at)

    publisher(buffer, store).publish(NOW + timedelta(hours=1))
    assert [p["channelId"] for p in buffer.posts].count("ig") == 1
    assert store.waiting_clips() == []


def test_missed_channel_is_given_up_once_the_others_have_posted(buffer, store, tmp_path):
    buffer.failures["ig"] = 500
    add_clips(store, tmp_path, "bir")
    publisher(buffer, store).publish(NOW)
    buffer.failures.clear()
    publisher(buffer, store).publish(NOW + timedelta(days=1))
    assert [p["channelId"] for p in buffer.posts] == ["yt", "tt"]
    assert store.waiting_clips() == []


def test_clip_nobody_took_gets_a_new_time(buffer, store, tmp_path):
    buffer.failures = {"yt": 500, "ig": 500, "tt": 500}
    add_clips(store, tmp_path, "bir")
    publisher(buffer, store).publish(NOW)
    buffer.failures.clear()
    publisher(buffer, store).publish(NOW + timedelta(days=1))
    assert len(buffer.posts) == 3
    assert all(p["dueAt"] > "2027-01-02" for p in buffer.posts)


def test_deleted_file_does_not_block_the_next_clip(buffer, store, tmp_path):
    paths = add_clips(store, tmp_path, "bir", "iki")
    paths[0].unlink()
    publisher(buffer, store).publish(NOW)
    assert {p["text"] for p in buffer.posts} == {"iki"}
    assert store.waiting_clips() == []


def test_wrong_key_is_an_error_without_the_key(buffer, store, tmp_path):
    add_clips(store, tmp_path, "bir")
    with pytest.raises(BufferError, match="401") as error:
        publisher(buffer, store, key="secret").publish(NOW)
    assert "secret" not in str(error.value)


def test_draft_is_sent_without_changing_anything(buffer, store, tmp_path):
    [path] = add_clips(store, tmp_path, "bir")
    publisher(buffer, store).send_draft(NOW)
    assert [p["saveToDraft"] for p in buffer.posts] == [True] * 3
    assert store.waiting_clips()[0].due_at is None and path.exists()
