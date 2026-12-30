import json
from pathlib import Path
from typing import Optional

from domain.paths import Paths
from model.transcript import TranscriptionMode
from service.diarize_speakers import diarize_speakers
from service.recognize_speech import recognize_speech
from utils.load_samples import load_samples
from utils.transcript_format import assign_speakers, build_sentences, extend_short_words

MIN_WORD_DURATION = 0.2


def transcribe_audio(
    audio_path: Path,
    mode: TranscriptionMode = TranscriptionMode.BOTH,
    language: str = "tr",
    speaker_diarization: bool = True,
    num_speakers: Optional[int] = None,
) -> list[Path]:
    """
    Transcribes audio with TinyASR and labels the speakers with sherpa-onnx.

    Args:
        audio_path: Path to the input audio file.
        mode: Output mode (SENTENCE, WORD, or BOTH).
        language: Language code of the speech, such as "tr" or "en".
        speaker_diarization: If False, every word belongs to SPEAKER_00.
        num_speakers: Number of speakers, or None to estimate it.
    """
    if not audio_path.exists():
        raise FileNotFoundError(audio_path)

    samples = load_samples(audio_path)

    print("-> Transcribing...")
    words = extend_short_words(recognize_speech(samples, language), MIN_WORD_DURATION)

    turns = []
    if speaker_diarization and words:
        print("-> Diarizing (Finding Speakers)...")
        turns = diarize_speakers(samples, num_speakers)
    words = assign_speakers(words, turns)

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
