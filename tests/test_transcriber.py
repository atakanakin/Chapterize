import shutil
import subprocess

import pytest

from chapterize.models import Word
from chapterize.speech.transcriber import Transcriber, extend_short_words

TEXT = "Arkadaşlar bugün çok acayip bir oyun oynayacağız. Dün gece yayında bunu denedim."


def test_short_word_stays_visible_without_covering_the_next():
    words = [Word("bir", 2.68, 2.72), Word("o", 3.0, 3.04), Word("an", 3.1, 3.6)]
    assert [w.end for w in extend_short_words(words, 0.2)] == [2.88, 3.1, 3.6]


def plain(items):
    text = " ".join(item.text for item in items)
    return text.replace(".", "").replace(",", "").lower()


def has_turkish_voice():
    if not shutil.which("say"):
        return False
    return "tr_TR" in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout


@pytest.mark.skipif(not has_turkish_voice(), reason="needs the macOS Turkish voice")
def test_turkish_speech_becomes_words_and_sentences(tmp_path):
    """Runs the real model on synthesized speech."""
    audio = tmp_path / "clip.wav"
    say = ["say", "-v", "Yelda", "-o", audio, "--data-format=LEI16@22050", TEXT]
    subprocess.run(say, check=True)

    transcript = Transcriber("tr").transcribe(audio)

    assert transcript.language == "tr"
    # Punctuation is the model's call, so only the spoken words are compared.
    expected = TEXT.replace(".", "").lower()
    assert plain(transcript.words) == plain(transcript.sentences) == expected
    words = transcript.words
    assert all(a.end <= b.start for a, b in zip(words, words[1:]))
