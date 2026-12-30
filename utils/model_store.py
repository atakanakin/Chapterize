"""Downloads the speech models once and keeps them outside data/, which every run wipes."""

import gzip
import io
import tarfile
import urllib.request
from pathlib import Path
from typing import Callable, Tuple

CACHE_DIR = Path.home() / ".cache" / "chapterize"

# Must match the commit in scripts/build_tinyasr.sh: the library reads its own model version.
TINYASR_MODELS = (
    "https://raw.githubusercontent.com/dkaraush/tinyasr/"
    "c2e03f26442ab2e4b9e14c3919a85eede2f86d84/models"
)
SHERPA_RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
SEGMENTATION = "sherpa-onnx-pyannote-segmentation-3-0"
EMBEDDING = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"

# A pack is named after the languages it holds. The first pack listing a language wins.
LANGUAGE_PACKS = (
    "tr-az en-es-it-pt fr-de nl-sv-no-da-is-af pl-cs-sk en-ru-uk ro-sq hu-fi-et "
    "bg-sr-hr-bs-sl-mk lt-lv el be ar he fa hi-mr-ur bn ta-te-kn-ml gu-bn-pa-si-or-as "
    "id-ms vi th-lo ja ko zh yue ka-hy kk-ky tt-ba uz tk tg mn my am ku en-km"
).split()


def pack_for_language(language: str) -> str:
    for pack in LANGUAGE_PACKS:
        if language.lower() in pack.split("-"):
            return pack
    supported = sorted({code for pack in LANGUAGE_PACKS for code in pack.split("-")})
    raise ValueError(f"Unsupported language '{language}'. Available: {supported}")


def fetch(url: str, dest: Path, unpack: Callable[[bytes], bytes] = bytes) -> Path:
    """Downloads url to dest unless it is already there."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"-> Downloading {dest.name}...")
    with urllib.request.urlopen(url, timeout=60) as response:
        content = unpack(response.read())
    partial = dest.with_name(dest.name + ".part")
    partial.write_bytes(content)
    partial.replace(dest)
    return dest


def get_asr_models(language: str) -> Tuple[Path, Path]:
    """Returns the paths of the recognizer and voice activity models."""
    files = (f"{pack_for_language(language)}.tzf", "silero_vad.onnx")
    asr, vad = (
        fetch(f"{TINYASR_MODELS}/{name}.gz", CACHE_DIR / name, gzip.decompress)
        for name in files
    )
    return asr, vad


def _segmentation_from_archive(archive: bytes) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:bz2") as tar:
        return tar.extractfile(f"{SEGMENTATION}/model.int8.onnx").read()


def get_diarization_models() -> Tuple[Path, Path]:
    """Returns the paths of the segmentation and speaker embedding models."""
    segmentation = fetch(
        f"{SHERPA_RELEASES}/speaker-segmentation-models/{SEGMENTATION}.tar.bz2",
        CACHE_DIR / "segmentation.int8.onnx",
        _segmentation_from_archive,
    )
    # "recongition" is how the upstream release tag is spelled.
    embedding = fetch(
        f"{SHERPA_RELEASES}/speaker-recongition-models/{EMBEDDING}",
        CACHE_DIR / EMBEDDING,
    )
    return segmentation, embedding
