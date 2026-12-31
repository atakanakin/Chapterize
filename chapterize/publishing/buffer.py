import base64
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, TypeVar

from chapterize.http import HttpError, post

API_URL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads"
MAX_UPLOAD = 100_000_000  # Bytes in a single request
UPLOAD_TIMEOUT = 900
ATTEMPTS = 3
YOUTUBE_TITLE_LENGTH = 100

T = TypeVar("T")

ORGANIZATIONS = """
query { account { organizations { id limits { scheduledPosts } } } }
"""
CHANNELS = """
query Channels($organization: OrganizationId!) {
  channels(input: {organizationId: $organization}) {
    id name displayName service isDisconnected isLocked isQueuePaused
  }
}
"""
POSTS = """
query Posts($input: PostsInput!, $after: String) {
  posts(first: 100, after: $after, input: $input) {
    edges { node { id status dueAt channelId } }
    pageInfo { hasNextPage endCursor }
  }
}
"""
CREATE_POST = """
mutation CreatePost($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id } }
    ... on MutationError { message }
  }
}
"""


class BufferError(Exception):
    """Buffer could not do what was asked. It may work later."""


class PostRefused(BufferError):
    """Buffer does not accept this post, so sending it again is pointless."""


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    service: str
    problem: Optional[str]  # Why nothing can be posted to it


@dataclass(frozen=True)
class Post:
    channel_id: str
    due_at: datetime
    is_scheduled: bool  # Not sent yet, so it counts towards the limit
    id: str


@dataclass(frozen=True)
class Organization:
    id: str
    scheduled_limit: int  # For each channel


def _problem(channel: dict) -> Optional[str]:
    if channel["isDisconnected"]:
        return "bağlantısı kopmuş"
    if channel["isLocked"]:
        return "kilitli"
    if channel["isQueuePaused"]:
        return "kuyruğu duraklatılmış"
    return None


def _utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class BufferClient:
    def __init__(
        self,
        key: str,
        api_url: str = API_URL,
        upload_url: str = UPLOAD_URL,
        retry_wait: float = 5,
    ):
        self._headers = {"Authorization": f"Bearer {key}", "User-Agent": "chapterize"}
        self._api_url = api_url
        self._upload_url = upload_url
        self._retry_wait = retry_wait

    def organization(self) -> Organization:
        found = self._query(ORGANIZATIONS)["account"]["organizations"]
        if not found:
            raise BufferError("The key belongs to no organization")
        return Organization(found[0]["id"], found[0]["limits"]["scheduledPosts"])

    def channels(self, organization: Organization) -> List[Channel]:
        found = self._query(CHANNELS, organization=organization.id)["channels"]
        return [
            Channel(c["id"], c["displayName"] or c["name"], c["service"], _problem(c))
            for c in found
        ]

    def posts(
        self, organization: Organization, channels: List[Channel], since: datetime
    ) -> List[Post]:
        """Posts of the channels that are due after a time, sent or not."""
        filters = {
            "channelIds": [c.id for c in channels],
            "status": ["scheduled", "sending", "sent"],
            "dueAt": {"start": _utc(since)},
        }
        order = [{"field": "dueAt", "direction": "asc"}]
        variables = {
            "input": {"organizationId": organization.id, "filter": filters, "sort": order}
        }
        posts = []
        while True:
            page = self._query(POSTS, **variables)["posts"]
            for node in (edge["node"] for edge in page["edges"]):
                due = datetime.fromisoformat(node["dueAt"])
                is_scheduled = node["status"] == "scheduled"
                posts.append(Post(node["channelId"], due, is_scheduled, node["id"]))
            if not page["pageInfo"]["hasNextPage"]:
                return posts
            variables["after"] = page["pageInfo"]["endCursor"]

    def upload(self, organization: Organization, video: Path) -> str:
        """Uploads a video and returns its id. Unused uploads expire after a week."""
        size = video.stat().st_size
        if size > MAX_UPLOAD:
            raise PostRefused(f"{video.name} is larger than 100 MB")
        metadata = {"filename": video.name, "organizationId": organization.id}
        encoded = (f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in metadata.items())
        headers = {
            **self._headers,
            "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Content-Length": str(size),
            "Upload-Length": str(size),
            "Upload-Metadata": ",".join(encoded),
        }

        def send() -> str:
            with open(video, "rb") as file:
                return post(self._upload_url, file, headers, UPLOAD_TIMEOUT)["id"]

        return self._with_retries(send)

    def create_post(
        self,
        channel: Channel,
        video_id: str,
        text: str,
        due: datetime,
        category_id: str,
        draft: bool = False,
    ) -> str:
        """Schedules a video on a channel and returns the id of the post."""
        content = {
            "channelId": channel.id,
            "text": text,
            "assets": [{"video": {"id": video_id}}],
            "schedulingType": "automatic",
            "mode": "customScheduled",
            "dueAt": _utc(due),
            "needsApproval": False,
            "saveToDraft": draft,
        }
        if channel.service == "youtube":
            title = text.replace("<", "").replace(">", "").strip()
            details = {"title": title[:YOUTUBE_TITLE_LENGTH], "categoryId": category_id}
            content["metadata"] = {"youtube": {**details, "type": "short"}}
        elif channel.service == "instagram":
            details = {"type": "reel", "shouldShareToFeed": True}
            content["metadata"] = {"instagram": details}
        elif channel.service == "facebook":
            content["metadata"] = {"facebook": {"type": "reel"}}

        # Not repeated on errors: the post may exist although the answer was lost.
        try:
            reply = self._send(CREATE_POST, {"input": content})["createPost"]
        except HttpError as error:
            raise BufferError(str(error)) from None
        if reply["__typename"] == "PostActionSuccess":
            return reply["post"]["id"]
        refused = reply["__typename"] == "InvalidInputError"
        raise (PostRefused if refused else BufferError)(reply["message"])

    def _query(self, query: str, **variables) -> dict:
        return self._with_retries(lambda: self._send(query, variables))

    def _send(self, query: str, variables: dict) -> dict:
        body = json.dumps({"query": query, "variables": variables}).encode()
        headers = {**self._headers, "Content-Type": "application/json"}
        reply = post(self._api_url, body, headers)
        if reply.get("errors"):
            raise BufferError("; ".join(e.get("message", "?") for e in reply["errors"]))
        return reply["data"]

    def _with_retries(self, send: Callable[[], T]) -> T:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return send()
            except HttpError as error:
                if attempt == ATTEMPTS or not error.is_temporary:
                    raise BufferError(str(error)) from None
                time.sleep(min(error.retry_after or self._retry_wait * attempt, 60))
        raise AssertionError("unreachable")
