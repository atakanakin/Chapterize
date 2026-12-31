import logging
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Optional

from chapterize.ai.clip_listener import ClipListener
from chapterize.ai.clip_selector import ClipSelector
from chapterize.ai.facecam_finder import FacecamFinder
from chapterize.ai.gemini import GeminiClient
from chapterize.models import Clip, ClipNotes, Short, Transcript
from chapterize.settings import Settings
from chapterize.sources import Source
from chapterize.speech.transcriber import Transcriber
from chapterize.video.renderer import Renderer
from chapterize.video.subtitles import SubtitleWriter
from chapterize.video.swearing import mask

log = logging.getLogger(__name__)
LISTENERS = 4  # Clips sent to Gemini at the same time


class Pipeline:
    """Turns one video into vertical shorts."""

    def __init__(
        self,
        transcriber: Transcriber,
        selector: ClipSelector,
        listener: ClipListener,
        facecam_finder: FacecamFinder,
        light: bool = False,
    ):
        self._transcriber = transcriber
        self._selector = selector
        self._listener = listener
        self._facecam_finder = facecam_finder
        self._subtitles = SubtitleWriter()
        self._light = light

    @classmethod
    def from_settings(cls, settings: Settings) -> "Pipeline":
        gemini = GeminiClient(settings.require("gemini_api_key"))
        vision_models = settings.gemini_vision_models
        return cls(
            Transcriber(settings.language),
            ClipSelector(gemini, settings.gemini_models, settings.engagement_threshold),
            ClipListener(gemini, vision_models),
            FacecamFinder(gemini, vision_models),
            settings.light,
        )

    def run(
        self, source: Source, output_dir: Path, max_speakers: Optional[int] = None
    ) -> List[Short]:
        """
        Writes the shorts to output_dir and returns them in video order.

        A clip that cannot be rendered is skipped. It is an error if all of them fail.
        """
        with tempfile.TemporaryDirectory(prefix="chapterize-") as name:
            work_dir = Path(name)
            log.info("Getting the audio of %s", source.id)
            audio = source.audio(work_dir)
            log.info("Transcribing")
            transcript = self._transcriber.transcribe(audio)
            log.info("Selecting clips")
            clips = self._selector.select(transcript)
            if not clips:
                log.warning("No clip scored high enough. See ENGAGEMENT_THRESHOLD")
                return []

            log.info("Listening to %d clips", len(clips))
            with ThreadPoolExecutor(LISTENERS) as pool:
                notes = list(
                    pool.map(
                        lambda clip: self._listen(audio, transcript, clip, max_speakers),
                        clips,
                    )
                )

            log.info("Getting the video")
            video = source.video(work_dir)
            facecam = self._facecam_finder.find(video)
            log.info("Facecam: %s", facecam or "none")
            renderer = Renderer(video, facecam, self._light)
            shorts, error = [], None
            for number, (clip, heard) in enumerate(zip(clips, notes), start=1):
                log.info("Rendering %d/%d: %s", number, len(clips), clip.title)
                file = work_dir / f"{source.id}_{number}.mp4"
                subtitles = work_dir / f"{number}.ass"
                try:
                    has_words = self._subtitles.write(subtitles, transcript, clip, heard)
                    renderer.render(audio, clip, file, subtitles if has_words else None)
                except Exception as e:
                    log.error("Could not render '%s': %s", clip.title, e)
                    error = e
                    continue
                output_dir.mkdir(parents=True, exist_ok=True)
                # Moved when complete, so output_dir never holds a partial file.
                path = Path(shutil.move(file, output_dir / file.name))
                title = mask(clip.title, heard.swear_words, transcript.language)
                shorts.append(Short(title, path))
            if error and not shorts:
                raise error
            return shorts

    def _listen(
        self,
        audio: Path,
        transcript: Transcript,
        clip: Clip,
        max_speakers: Optional[int],
    ) -> ClipNotes:
        try:
            return self._listener.listen(audio, transcript, clip, max_speakers)
        except Exception as error:
            # The short is still worth making in one color.
            log.warning("'%s' gets one subtitle color and no masked words: %s", clip.title, error)
            return ClipNotes()
