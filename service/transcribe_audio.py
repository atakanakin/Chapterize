import json
from pathlib import Path

from domain.paths import Paths
from model.transcript import TranscriptionMode
from service.recognize_speech import recognize_speech
from utils.media import stream_samples
from utils.transcript_format import build_sentences, extend_short_words

MIN_WORD_DURATION = 0.2


def transcribe_audio(
    audio_path: Path,
    mode: TranscriptionMode = TranscriptionMode.BOTH,
    language: str = "tr",
) -> list[Path]:
    """
    Transcribes audio with TinyASR.

    Args:
        audio_path: Path to the input audio file.
        mode: Output mode (SENTENCE, WORD, or BOTH).
        language: Language code of the speech, such as "tr" or "en".
    """
    if not audio_path.exists():
        raise FileNotFoundError(audio_path)

    print("-> Transcribing...")
    words = recognize_speech(stream_samples(audio_path), language)
    words = extend_short_words(words, MIN_WORD_DURATION)

    outputs = []
    if mode in (TranscriptionMode.SENTENCE, TranscriptionMode.BOTH):
        outputs.append(("sentence", "segments", build_sentences(words)))
    if mode in (TranscriptionMode.WORD, TranscriptionMode.BOTH):
        outputs.append(("word", "words", words))

    written_files: list[Path] = []
    for name, key, items in outputs:
        path = Paths.get_transcript_dir() / f"{audio_path.stem}.{name}.json"
        payload = {"language": language, "mode": name, key: items}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        written_files.append(path)
    return written_files
