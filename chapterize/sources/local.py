import re
from pathlib import Path


class LocalVideo:
    """A video file on this computer. It is only read, never changed."""

    def __init__(self, path: Path):
        self._path = path.resolve()
        self.id = re.sub(r"\W+", "_", path.stem).strip("_") or "video"

    def audio(self, directory: Path) -> Path:
        return self._path

    def video(self, directory: Path) -> Path:
        return self._path
