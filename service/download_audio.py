from pathlib import Path
import yt_dlp
from domain.paths import Paths


def download_audio(
    youtube_url: str,
    quiet: bool = False,
) -> Path:
    """
    Downloads audio from a YouTube video, in its original format.
    """
    audio_dir = Paths.get_audio_dir()

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": str(audio_dir / "%(id)s.%(ext)s"),
        "quiet": quiet,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(youtube_url, download=True)
        audio_path = Path(ydl.prepare_filename(info))

    if not audio_path.exists():
        raise RuntimeError("Audio download failed")

    return audio_path
