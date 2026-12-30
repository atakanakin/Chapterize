import base64
import json
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel

from core.config import GEMINI_VISION_MODELS
from utils.llm_helper import ask_gemini
from utils.media import encode_audio_clip
from utils.transcript_format import Turn

PROMPT = Path("prompt/speaker_system.md")


class Line(BaseModel):
    line: int
    speaker: int


class LineSpeakers(BaseModel):
    lines: List[Line]


def identify_speakers(
    audio_path: Path,
    sentence_transcript_path: Path,
    start: float,
    end: float,
    max_speakers: Optional[int] = None,
) -> List[Turn]:
    """Lets Gemini listen to a clip and tell who says each sentence of it."""
    with open(sentence_transcript_path, "r", encoding="utf-8") as f:
        segments = json.load(f)["segments"]
    segments = [s for s in segments if s["start"] >= start and s["end"] <= end]
    if not segments:
        return []

    text = "\n".join(
        f"{i} [{s['start'] - start:.1f}-{s['end'] - start:.1f}] {s['text']}"
        for i, s in enumerate(segments)
    )
    if max_speakers:
        text += f"\n\nThe clip has at most {max_speakers} speakers."
    audio = {
        "type": "audio",
        "mime_type": "audio/mp3",
        "data": base64.b64encode(encode_audio_clip(audio_path, start, end)).decode(),
    }
    content = [audio, {"type": "text", "text": text}]
    reply = ask_gemini(GEMINI_VISION_MODELS, PROMPT, content, LineSpeakers)

    speakers = {item.line: item.speaker for item in reply.lines}
    return [
        (s["start"], s["end"], speakers[i])
        for i, s in enumerate(segments)
        if i in speakers
    ]
