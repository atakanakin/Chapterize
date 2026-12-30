"""Runs the real models on synthesized Turkish speech (macOS only)."""

import json
import shutil
import subprocess

import pytest

from domain.paths import Paths

TEXT = "Arkadaşlar bugün çok acayip bir oyun oynayacağız. Dün gece yayında bunu denedim."


def plain(text):
    return text.replace(".", "").replace(",", "").lower()


def has_turkish_voice():
    if not shutil.which("say"):
        return False
    return "tr_TR" in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout


@pytest.mark.skipif(not has_turkish_voice(), reason="needs the macOS Turkish voice")
def test_turkish_audio_becomes_sentence_and_word_transcripts(tmp_path):
    from service.transcribe_audio import transcribe_audio

    audio = tmp_path / "clip.wav"
    subprocess.run(
        ["say", "-v", "Yelda", "-o", audio, "--data-format=LEI16@22050", TEXT], check=True
    )
    old = Paths._root
    Paths.configure(tmp_path / "data")
    try:
        sentence_path, word_path = transcribe_audio(audio, language="tr", num_speakers=1)
    finally:
        Paths.configure(old)

    sentences = json.loads(sentence_path.read_text())
    words = json.loads(word_path.read_text())["words"]
    assert sentences["language"] == "tr"
    # Punctuation is the model's call, so only the spoken words are compared.
    assert plain(" ".join(s["text"] for s in sentences["segments"])) == plain(TEXT)
    assert plain(" ".join(w["text"] for w in words)) == plain(TEXT)
    assert all(a["end"] <= b["start"] for a, b in zip(words, words[1:]))
    assert {w["speaker"] for w in words} == {"SPEAKER_00"}
