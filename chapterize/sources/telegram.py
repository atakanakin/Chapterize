import json
import logging
from dataclasses import dataclass
from typing import List, Optional

from chapterize.http import HttpError, post
from chapterize.sources.youtube import find_video_ids
from chapterize.store import Store

log = logging.getLogger(__name__)
API_URL = "https://api.telegram.org"
MAX_LENGTH = 4096  # Characters in one message
OFFSET = "telegram_offset"


@dataclass(frozen=True)
class Message:
    update_id: int
    chat_id: str
    text: str  # With the addresses of links that are hidden behind words


def _message(update: dict) -> Message:
    message = update.get("message", {})
    entities = message.get("entities", []) + message.get("caption_entities", [])
    texts = [message.get("text"), message.get("caption"), *(e.get("url") for e in entities)]
    chat_id = str(message.get("chat", {}).get("id", ""))
    return Message(update["update_id"], chat_id, "\n".join(filter(None, texts)))


class TelegramBot:
    """Talks to one chat. Needs a bot token from @BotFather."""

    def __init__(self, token: str, chat_id: Optional[str], api_url: str = API_URL):
        self.chat_id = chat_id
        self._url = f"{api_url}/bot{token}"

    def messages(self, offset: int) -> List[Message]:
        """The next messages. Telegram deletes the ones before the offset."""
        updates = self._call("getUpdates", offset=offset, allowed_updates=["message"])
        return [_message(update) for update in updates]

    def send(self, text: str) -> None:
        part = ""
        for line in text.split("\n"):
            line = line[:MAX_LENGTH]
            if part and len(part) + 1 + len(line) > MAX_LENGTH:
                self._send(part)
                part = line
            else:
                part = f"{part}\n{line}" if part else line
        self._send(part)

    def _send(self, text: str) -> None:
        preview = {"is_disabled": True}
        self._call(
            "sendMessage", chat_id=self.chat_id, text=text, link_preview_options=preview
        )

    def _call(self, method: str, **values):
        headers = {"Content-Type": "application/json"}
        return post(f"{self._url}/{method}", json.dumps(values).encode(), headers)["result"]


class TelegramInbox:
    """Queues the YouTube links that were sent to the bot."""

    def __init__(self, bot: TelegramBot, store: Store):
        self._bot = bot
        self._store = store

    def collect(self) -> List[str]:
        """Reads all new messages and returns what happened."""
        offset = int(self._store.get(OFFSET) or 0)
        if not self._bot.chat_id:
            # Nothing is marked as read, so the messages are still there later.
            chats = {m.chat_id for m in self._bot.messages(offset) if m.chat_id}
            return [f"Set TELEGRAM_CHAT_ID to your chat: {chat}" for chat in sorted(chats)]

        results = []
        while messages := self._bot.messages(offset):
            for message in messages:
                if message.chat_id == self._bot.chat_id:
                    answer = self._queue(message.text)
                    results.append(answer)
                    self._reply(answer)
                offset = message.update_id + 1
                self._store.set(OFFSET, str(offset))
        return results

    def _queue(self, text: str) -> str:
        ids = find_video_ids(text)
        if not ids:
            return "YouTube linki bulamadım. Video linki atarsan sıraya alırım."
        added = [video_id for video_id in ids if self._store.add_video(video_id)]
        if not added:
            return "Bu zaten sırada ya da daha önce işlendi."
        return f"👍 {len(added)} video sıraya alındı."

    def _reply(self, text: str) -> None:
        try:
            self._bot.send(text)
        except HttpError as error:
            log.warning("Could not answer on Telegram: %s", error)
