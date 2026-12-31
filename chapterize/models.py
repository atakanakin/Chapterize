from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import FrozenSet, List, Tuple

SENTENCE_ENDINGS = (".", "?", "!", "…")
MAX_PAUSE = 1.0


@dataclass(frozen=True)
class Word:
    """Spoken text with its times in seconds. Also used for whole sentences."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Transcript:
    language: str
    words: List[Word]

    @cached_property
    def sentences(self) -> List[Word]:
        """The words joined into sentences, by punctuation and pauses."""
        groups: List[List[Word]] = []
        for word in self.words:
            previous = groups[-1][-1] if groups else None
            if (
                previous is None
                or previous.text.endswith(SENTENCE_ENDINGS)
                or word.start - previous.end > MAX_PAUSE
            ):
                groups.append([])
            groups[-1].append(word)
        return [
            Word(" ".join(w.text for w in group), group[0].start, group[-1].end)
            for group in groups
        ]


@dataclass(frozen=True)
class Clip:
    """A part of the video that is worth publishing."""

    title: str
    start: float
    end: float
    engagement_score: float

    def within(self, words: List[Word]) -> List[Word]:
        return [w for w in words if w.start >= self.start and w.end <= self.end]


@dataclass(frozen=True)
class ClipNotes:
    """What was heard in a clip."""

    turns: List[Tuple[float, float, int]] = field(default_factory=list)  # start, end, speaker
    swear_words: FrozenSet[str] = frozenset()


@dataclass(frozen=True)
class Box:
    """A part of the frame, with values from 0 to 1."""

    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Short:
    title: str
    path: Path
