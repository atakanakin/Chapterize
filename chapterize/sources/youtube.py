import re
from pathlib import Path
from typing import List, Optional

MAX_HEIGHT = 1080
VIDEO_URL = re.compile(
    r"(?:https?://)?(?:www\.|m\.|music\.)?"
    r"(?:youtube\.com/(?:watch\?(?:\S*?&)?v=|shorts/|live/|embed/)|youtu\.be/)"
    r"([\w-]{11})(?![\w-])"
)


def find_video_ids(text: str) -> List[str]:
    """Returns the ids of all YouTube links in a text, each one once."""
    return list(dict.fromkeys(VIDEO_URL.findall(text)))


class YouTubeVideo:
    def __init__(self, video_id: str, cookies: Optional[Path] = None):
        """cookies: a Netscape cookies file, for servers that YouTube blocks."""
        self.id = video_id
        self._cookies = cookies

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"

    def audio(self, directory: Path) -> Path:
        return self._download("bestaudio/best", directory, "audio")

    def video(self, directory: Path) -> Path:
        formats = f"bestvideo[height<={MAX_HEIGHT}]/best"
        return self._download(formats, directory, "video")

    def _download(self, formats: str, directory: Path, name: str) -> Path:
        import yt_dlp  # Imported late, because it can be updated when the program starts

        options = {
            "format": formats,
            "outtmpl": str(directory / f"{name}.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
        }
        if self._cookies:
            options["cookiefile"] = str(self._cookies)
        with yt_dlp.YoutubeDL(options) as ydl:
            return Path(ydl.prepare_filename(ydl.extract_info(self.url, download=True)))
