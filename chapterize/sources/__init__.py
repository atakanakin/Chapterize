from pathlib import Path
from typing import Optional, Protocol

from chapterize.sources.local import LocalVideo
from chapterize.sources.youtube import VIDEO_URL, YouTubeVideo


class Source(Protocol):
    """Where a video comes from. Downloads go to the given directory."""

    id: str

    def audio(self, directory: Path) -> Path: ...

    def video(self, directory: Path) -> Path: ...


def open_source(text: str, cookies: Optional[Path] = None) -> Source:
    """Finds the video behind a YouTube link or a file path."""
    if match := VIDEO_URL.match(text):
        return YouTubeVideo(match[1], cookies)
    path = Path(text).expanduser()
    if path.is_file():
        return LocalVideo(path)
    raise ValueError(f"Neither a YouTube video link nor a file: {text}")
