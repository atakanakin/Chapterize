from typing import Optional

from domain.paths import Paths
from domain.audio import Audio
from domain.video import Video
from service.download_audio import download_audio
from service.download_video import download_video
from utils.cleanup import cleanup_data_dir, move_shorts_to_final


def run_pipeline(
    youtube_url: str, language: str = "tr", num_speakers: Optional[int] = None
) -> None:
    """
    Full pipeline to create shorts from a YouTube video.
    """
    cleanup_data_dir()

    lock_file = Paths.get_lock_file()
    if lock_file.exists():
        raise RuntimeError("Pipeline is already running. Lock file exists.")
    lock_file.touch()

    try:
        audio_file_path = download_audio(youtube_url)
        audio = Audio(audio_file_path)
        shorts = audio.run_all(language=language, num_speakers=num_speakers)

        video_file_path = download_video(youtube_url)
        video = Video(video_file_path)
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
