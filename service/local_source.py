import re
from pathlib import Path
from typing import Optional

from domain.paths import Paths


def find_local_file(source: str) -> Optional[Path]:
    """Returns the path if source is a file on disk, or None if it is a URL."""
    path = Path(source).expanduser()
    if not path.is_file():
        return None
    path = path.resolve()
    if path.is_relative_to(Paths._root.resolve()):
        raise ValueError(f"Move {path.name} out of {Paths._root}: every run wipes it")
    return path


def link_local_file(path: Path) -> Path:
    """Links the file into the video directory, under a name ffmpeg filters accept."""
    name = re.sub(r"\W+", "_", path.stem).strip("_") or "video"
    link = Paths.get_video_dir() / f"{name}{path.suffix}"
    link.symlink_to(path)
    return link
