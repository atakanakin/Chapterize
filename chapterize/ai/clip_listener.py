import base64
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

from chapterize.ai.gemini import GeminiClient
from chapterize.media import encode_audio_clip
from chapterize.models import Clip, ClipNotes, Transcript


class Line(BaseModel):
    line: int
    speaker: int


class Suspect(BaseModel):
    """The meaning comes first, because small models otherwise go by the spelling."""

    word: str = Field(description="One word, exactly as written in the transcript")
    meaning: str = Field(description="What it means in its sentence, in English")
    vulgar: bool = Field(description="Whether that meaning is vulgar")


class Heard(BaseModel):
    lines: List[Line]
    suspects: List[Suspect]


class ClipListener:
    """Lets Gemini listen to a clip and tell who speaks and which words are swearing."""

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
        swear_words = frozenset(s.word for s in reply.suspects if s.vulgar)
        return ClipNotes(turns, swear_words)
