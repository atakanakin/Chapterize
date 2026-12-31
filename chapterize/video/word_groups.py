"""Decides which words are shown together in the subtitles."""

from dataclasses import dataclass
from typing import List, Tuple

from chapterize.models import SENTENCE_ENDINGS, Word

GROUP_WORDS = 4
GROUP_PAUSE = 0.6
LINE_CHARS = 20  # Fits the frame width at the subtitle font size

Turn = Tuple[float, float, int]  # start, end, speaker


@dataclass(frozen=True)
class SpokenWord(Word):
    speaker: int = 0


def assign_speakers(words: List[Word], turns: List[Turn]) -> List[SpokenWord]:
    """Labels each word with the speaker it overlaps most, or else the nearest one."""

    def closeness(word: Word, turn: Turn) -> float:
        # Positive: seconds of overlap. Negative: distance to the turn.
        return min(word.end, turn[1]) - max(word.start, turn[0])

    labelled = []
    for word in words:
        speaker = max(turns, key=lambda t: closeness(word, t))[2] if turns else 0
        labelled.append(SpokenWord(word.text, word.start, word.end, speaker))
    return labelled


def _fits_two_lines(words: List[SpokenWord]) -> bool:
    lines, length = 1, 0
    for word in words:
        added = len(word.text) + (1 if length else 0)
        if length and length + added > LINE_CHARS:
            lines, length, added = lines + 1, 0, len(word.text)
        length += added
    return lines <= 2


def _split_evenly(words: List[SpokenWord], count: int) -> List[List[SpokenWord]]:
    """Splits into count parts, with the longer ones first."""
    size, longer = divmod(len(words), count)
    parts, position = [], 0
    for i in range(count):
        end = position + size + (1 if i < longer else 0)
        parts.append(words[position:end])
        position = end
    return parts


def group_words(words: List[SpokenWord]) -> List[List[SpokenWord]]:
    """Groups up to four words by one speaker that fit on two lines."""
    phrases: List[List[SpokenWord]] = []
    for word in words:
        previous = phrases[-1][-1] if phrases else None
        if (
            previous is None
            or previous.text.endswith(SENTENCE_ENDINGS)
            or word.start - previous.end > GROUP_PAUSE
            or word.speaker != previous.speaker
        ):
            phrases.append([])
        phrases[-1].append(word)

    groups = []
    for phrase in phrases:
        count = -(-len(phrase) // GROUP_WORDS)
        while count < len(phrase) and not all(
            _fits_two_lines(part) for part in _split_evenly(phrase, count)
        ):
            count += 1
        groups += _split_evenly(phrase, count)
    return groups
