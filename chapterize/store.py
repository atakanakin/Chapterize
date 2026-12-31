import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Set

from chapterize.models import Short

MAX_ATTEMPTS = 3
SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY,
    added_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    done_at TEXT
);
CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY,
    video_id TEXT NOT NULL REFERENCES videos (id),
    title TEXT NOT NULL,
    path TEXT NOT NULL,
    due_at TEXT,
    done_at TEXT
);
CREATE TABLE IF NOT EXISTS posts (
    clip_id INTEGER NOT NULL REFERENCES clips (id),
    channel_id TEXT NOT NULL,
    post_id TEXT,
    error TEXT,
    PRIMARY KEY (clip_id, channel_id)
);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class QueuedVideo:
    id: str
    attempts: int


@dataclass(frozen=True)
class WaitingClip:
    id: int
    title: str
    path: Path
    due_at: Optional[datetime]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _time(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


class Store:
    """What has to survive between runs: queued videos, clips and their posts."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with closing(self._connect()) as db:
            db.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self._path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _write(self, sql: str, *values) -> int:
        """Runs one statement and returns the number of changed rows."""
        with closing(self._connect()) as db, db:
            return db.execute(sql, values).rowcount

    def _read(self, sql: str, *values) -> List[sqlite3.Row]:
        with closing(self._connect()) as db:
            return db.execute(sql, values).fetchall()

    # Videos

    def add_video(self, video_id: str) -> bool:
        """Queues a video. False if it is already queued or done."""
        added = self._write(
            "INSERT INTO videos (id, added_at) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET attempts = 0, error = NULL "
            "WHERE done_at IS NULL AND attempts >= ?",
            video_id,
            _now(),
            MAX_ATTEMPTS,
        )
        return added > 0

    def pending_videos(self) -> List[QueuedVideo]:
        rows = self._read(
            "SELECT id, attempts FROM videos "
            "WHERE done_at IS NULL AND attempts < ? ORDER BY added_at, rowid",
            MAX_ATTEMPTS,
        )
        return [QueuedVideo(row["id"], row["attempts"]) for row in rows]

    def start_attempt(self, video_id: str) -> None:
        """Counted at the start, so a video that kills the program is given up too."""
        self._write("UPDATE videos SET attempts = attempts + 1 WHERE id = ?", video_id)

    def record_failure(self, video_id: str, error: str) -> None:
        self._write("UPDATE videos SET error = ? WHERE id = ?", error, video_id)

    def finish_video(self, video_id: str, shorts: List[Short]) -> None:
        with closing(self._connect()) as db, db:
            db.executemany(
                "INSERT INTO clips (video_id, title, path) VALUES (?, ?, ?)",
                [(video_id, short.title, str(short.path)) for short in shorts],
            )
            db.execute(
                "UPDATE videos SET done_at = ?, error = NULL WHERE id = ?",
                (_now(), video_id),
            )

    # Clips and their posts

    def waiting_clips(self) -> List[WaitingClip]:
        rows = self._read(
            "SELECT id, title, path, due_at FROM clips WHERE done_at IS NULL ORDER BY id"
        )
        return [
            WaitingClip(row["id"], row["title"], Path(row["path"]), _time(row["due_at"]))
            for row in rows
        ]

    def finish_clip(self, clip_id: int) -> None:
        self._write("UPDATE clips SET done_at = ? WHERE id = ?", _now(), clip_id)

    def set_due(self, clip_id: int, due: datetime) -> None:
        value = due.astimezone(timezone.utc).isoformat()
        self._write("UPDATE clips SET due_at = ? WHERE id = ?", value, clip_id)

    def last_due(self) -> Optional[datetime]:
        return _time(self._read("SELECT max(due_at) AS due FROM clips")[0]["due"])

    def add_post(
        self,
        clip_id: int,
        channel_id: str,
        post_id: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        """Remembers that a clip was scheduled on a channel, or refused by it."""
        self._write(
            "INSERT OR REPLACE INTO posts VALUES (?, ?, ?, ?)",
            clip_id,
            channel_id,
            post_id,
            error,
        )

    def handled_channels(self, clip_id: int) -> Set[str]:
        rows = self._read("SELECT channel_id FROM posts WHERE clip_id = ?", clip_id)
        return {row["channel_id"] for row in rows}

    # Other values

    def get(self, key: str) -> Optional[str]:
        rows = self._read("SELECT value FROM state WHERE key = ?", key)
        return rows[0]["value"] if rows else None

    def set(self, key: str, value: str) -> None:
        self._write("INSERT OR REPLACE INTO state VALUES (?, ?)", key, value)
