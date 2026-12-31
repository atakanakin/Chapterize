from typing import List

from pydantic import BaseModel, Field

from chapterize.ai.gemini import GeminiClient
from chapterize.models import Clip, Transcript, Word

MAX_DURATION = 180  # YouTube does not accept longer Shorts


class Candidate(BaseModel):
    first_line: int = Field(description="Number of the clip's first transcript line")
    last_line: int = Field(description="Number of the clip's last line, included")
    title: str = Field(description="Caption in the language of the transcript")
    engagement_score: float = Field(ge=0, le=1)


class Selection(BaseModel):
    clips: List[Candidate]


def _as_text(transcript: Transcript) -> str:
    """One numbered line per sentence, which takes far fewer tokens than JSON."""
    lines = "\n".join(
        f"{i} [{s.start:.1f}-{s.end:.1f}] {s.text}"
        for i, s in enumerate(transcript.sentences)
    )
    return (
        f'<transcript language="{transcript.language}">\n{lines}\n</transcript>\n\n'
        "Based on the transcript above, select the clips."
    )


def _usable_clips(candidates: List[Candidate], sentences: List[Word]) -> List[Clip]:
    """Drops invalid candidates and the weaker of two overlapping ones."""
    chosen: List[Clip] = []
    for item in sorted(candidates, key=lambda c: c.engagement_score, reverse=True):
        if not 0 <= item.first_line <= item.last_line < len(sentences):
            continue
        start = sentences[item.first_line].start
        end = sentences[item.last_line].end
        overlaps = any(start < clip.end and clip.start < end for clip in chosen)
        if end - start <= MAX_DURATION and not overlaps:
            chosen.append(Clip(item.title.strip(), start, end, item.engagement_score))
    return sorted(chosen, key=lambda clip: clip.start)


class ClipSelector:
    """Picks the moments of a transcript that work as standalone shorts."""

    def __init__(self, gemini: GeminiClient, models: List[str], threshold: float):
        self._gemini = gemini
        self._models = models
        self._threshold = threshold

    def select(self, transcript: Transcript) -> List[Clip]:
        if not transcript.sentences:
            return []
        reply = self._gemini.ask(
            self._models, "clip_selector", _as_text(transcript), Selection
        )
        clips = _usable_clips(reply.clips, transcript.sentences)
        return [c for c in clips if c.engagement_score >= self._threshold]
