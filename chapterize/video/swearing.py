"""Hides one letter of the swear words that Gemini marked in a clip."""

import re
from typing import Iterable

VOWELS = "aeıioöuüâîû"


def _lower(text: str, language: str) -> str:
    if language in ("tr", "az"):
        text = text.replace("I", "ı")
    return text.replace("İ", "i").lower()


def _normalize(text: str, language: str) -> str:
    return re.sub(r"[\W_]", "", _lower(text, language))


def mask(text: str, swear_words: Iterable[str], language: str) -> str:
    """Replaces one letter with a star in every word of text that is a swear word."""
    listed = {_normalize(w, language) for entry in swear_words for w in entry.split()}
    listed.discard("")
    # Splitting on a group keeps the spaces as they are.
    return "".join(
        _mask_word(part, language) if _normalize(part, language) in listed else part
        for part in re.split(r"(\s+)", text)
    )


def _mask_word(word: str, language: str) -> str:
    """Hides the first vowel after the first letter, or else the middle letter."""
    letters = [i for i, char in enumerate(word) if char.isalpha()]
    if len(letters) < 2:
        return word
    hidden = next(
        (i for i in letters[1:] if _lower(word[i], language) in VOWELS),
        letters[len(letters) // 2],
    )
    return f"{word[:hidden]}*{word[hidden + 1:]}"
