from dataclasses import replace
from pathlib import Path
from typing import List

from chapterize.media import stream_samples
from chapterize.models import Transcript, Word
from chapterize.speech.tinyasr import recognize_speech

MIN_WORD_DURATION = 0.2


def extend_short_words(words: List[Word], min_duration: float) -> List[Word]:
    """Keeps very short words on screen longer, without overlapping the next word."""
    extended = []
    for i, word in enumerate(words):
        end = max(word.end, round(word.start + min_duration, 3))
        if i + 1 < len(words):
            end = min(end, max(word.end, words[i + 1].start))
        extended.append(replace(word, end=end))
    return extended


class Transcriber:
    """Turns speech into text on the CPU, with TinyASR."""

    def __init__(self, language: str):
        self._language = language

    def transcribe(self, audio: Path) -> Transcript:
        words = recognize_speech(stream_samples(audio), self._language)
        return Transcript(self._language, extend_short_words(words, MIN_WORD_DURATION))
