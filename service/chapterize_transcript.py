import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List

from pydantic import BaseModel, Field

from core.config import GEMINI_MODELS
from domain.paths import Paths
from model.chapter import Chapter
from utils.llm_helper import ask_gemini

PROMPT = Path("prompt/chapterize_system.md")
MAX_DURATION = 180  # YouTube does not accept longer Shorts


class Clip(BaseModel):
    first_line: int = Field(description="Number of the clip's first transcript line")
    last_line: int = Field(description="Number of the clip's last line, included")
    title: str = Field(description="Caption in the language of the transcript")
    engagement_score: float = Field(ge=0, le=1)


class ClipSelection(BaseModel):
    clips: List[Clip]


def load_transcript(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(path)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_chapters(transcript_path: Path, chapters: List[Chapter]) -> Path:
    """
    Writes chapter JSON to data/chapters using transcript base name.
    """
    output_path = Paths.get_chapter_dir() / f"{transcript_path.stem.split('.')[0]}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        payload = {"chapters": [asdict(ch) for ch in chapters]}
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return output_path


def format_transcript(transcript: dict) -> str:
    """One numbered line per segment, which takes far fewer tokens than JSON."""
    lines = "\n".join(
        f"{i} [{s['start']:.1f}-{s['end']:.1f}] {s['text']}"
        for i, s in enumerate(transcript["segments"])
    )
    return (
        f'<transcript language="{transcript["language"]}">\n{lines}\n</transcript>\n\n'
        "Based on the transcript above, select the clips."
    )


def to_chapters(clips: List[Clip], segments: List[Dict]) -> List[Chapter]:
    """Drops unusable clips and the weaker of two overlapping ones."""
    chosen: List[Chapter] = []
    for clip in sorted(clips, key=lambda c: c.engagement_score, reverse=True):
        if not 0 <= clip.first_line <= clip.last_line < len(segments):
            continue
        start = float(segments[clip.first_line]["start"])
        end = float(segments[clip.last_line]["end"])
        overlaps = any(start < ch.end and ch.start < end for ch in chosen)
        if end - start <= MAX_DURATION and not overlaps:
            chosen.append(Chapter(clip.title, start, end, clip.engagement_score))
    return sorted(chosen, key=lambda ch: ch.start)


def chapterize_transcript(transcript_path: Path) -> Path:
    """
    Lets Gemini pick the clips and writes them to disk.

    Returns:
        Path: written chapter file path
    """
    transcript = load_transcript(transcript_path)
    selection = ask_gemini(
        GEMINI_MODELS, PROMPT, format_transcript(transcript), ClipSelection
    )
    chapters = to_chapters(selection.clips, transcript["segments"])
    return write_chapters(transcript_path, chapters)
