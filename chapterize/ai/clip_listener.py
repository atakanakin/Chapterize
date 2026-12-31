import base64
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel

from chapterize.ai.gemini import GeminiClient
from chapterize.media import encode_audio_clip
from chapterize.models import Clip, ClipNotes, Transcript


class Line(BaseModel):
    line: int
    speaker: int


class Heard(BaseModel):
    lines: List[Line]


class ClipListener:
    """Lets Gemini listen to a clip and tell who says each sentence of it."""

    def __init__(self, gemini: GeminiClient, models: List[str]):
        self._gemini = gemini
        self._models = models

    def listen(
        self,
        audio: Path,
        transcript: Transcript,
        clip: Clip,
        max_speakers: Optional[int] = None,
    ) -> ClipNotes:
        sentences = clip.within(transcript.sentences)
        if not sentences:
            return ClipNotes()

        text = "\n".join(
            f"{i} [{s.start - clip.start:.1f}-{s.end - clip.start:.1f}] {s.text}"
            for i, s in enumerate(sentences)
        )
        if max_speakers:
            text += f"\n\nThe clip has at most {max_speakers} speakers."
        sound = base64.b64encode(encode_audio_clip(audio, clip.start, clip.end))
        content = [
            {"type": "audio", "mime_type": "audio/mp3", "data": sound.decode()},
            {"type": "text", "text": text},
        ]
        reply = self._gemini.ask(self._models, "clip_listener", content, Heard)

        speakers = {item.line: item.speaker for item in reply.lines}
        turns = [
            (s.start, s.end, speakers[i])
            for i, s in enumerate(sentences)
            if i in speakers
        ]
        return ClipNotes(turns=turns)
