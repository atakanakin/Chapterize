from typing import Optional

from domain.paths import Paths
from domain.audio import Audio
from domain.video import Video
from model.video_quality import VideoQuality
from service.download_audio import download_audio
from service.download_video import download_video
from service.local_source import find_local_file, link_local_file
from utils.cleanup import cleanup_data_dir, move_shorts_to_final


def run_pipeline(
    source: str,
    language: str = "tr",
    max_speakers: Optional[int] = None,
    light: bool = False,
) -> None:
    """
    Full pipeline to create shorts from a YouTube URL or a local video file.
    """
    local_file = find_local_file(source)
    cleanup_data_dir()

    lock_file = Paths.get_lock_file()
    if lock_file.exists():
        raise RuntimeError("Pipeline is already running. Lock file exists.")
    lock_file.touch()

    try:
        if local_file:
            audio_file_path = video_file_path = link_local_file(local_file)
        else:
            audio_file_path = download_audio(source)
        audio = Audio(audio_file_path)
        shorts = audio.run_all(language=language, max_speakers=max_speakers)

        if not local_file:
            quality = VideoQuality.P720 if light else VideoQuality.P1080
            video_file_path = download_video(source, quality=quality)
        video = Video(video_file_path, light=light)
        video.find_streamer()

        for i, short in enumerate(shorts, start=1):
            print(f"-> Rendering short {i}/{len(shorts)}...")
            video.render_short(
                audio_path=audio_file_path,
                start_time=short.chapter.start,
                end_time=short.chapter.end,
                output_path=Paths.get_short_output_dir()
                / f"{short.subtitle_path.stem}.mp4",
                subtitle_path=short.subtitle_path,
            )
        move_shorts_to_final()
    finally:
        if lock_file.exists():
            lock_file.unlink()
