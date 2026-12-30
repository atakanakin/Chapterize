"""Speech recognition with TinyASR (https://github.com/dkaraush/tinyasr) through its C API."""

import ctypes
import json
import os
import platform
from functools import cache
from pathlib import Path
from typing import Dict, List

import numpy as np

from utils.load_samples import SAMPLE_RATE
from utils.model_store import get_asr_models

NATIVE_DIR = Path(__file__).resolve().parent.parent / "native"
CHUNK = SAMPLE_RATE * 10
ERROR_SIZE = 512
FLOATS = ctypes.POINTER(ctypes.c_float)


@cache
def _library() -> ctypes.CDLL:
    system = platform.system().lower()
    extension = "dylib" if system == "darwin" else "so"
    path = NATIVE_DIR / f"{system}-{platform.machine()}" / f"libtinyasr.{extension}"
    if not path.exists():
        raise RuntimeError(f"{path} not found. Build it with scripts/build_tinyasr.sh")

    lib = ctypes.CDLL(str(path))
    ptr, text, size = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t
    signatures = {
        "tinyasr_load_file": (ptr, [text, text, text, size]),
        "tinyasr_set_threads": (None, [ptr, ctypes.c_uint32]),
        "tinyasr_free": (None, [ptr]),
        "tinyasr_file_new": (ptr, [ptr, text, ctypes.c_uint32, text, size]),
        "tinyasr_file_push": (None, [ptr, FLOATS, size]),
        "tinyasr_file_finish": (None, [ptr]),
        "tinyasr_file_next": (text, [ptr]),
        "tinyasr_file_free": (None, [ptr]),
    }
    for name, (restype, argtypes) in signatures.items():
        function = getattr(lib, name)
        function.restype, function.argtypes = restype, argtypes
    return lib


def recognize_speech(samples: np.ndarray, language: str) -> List[Dict]:
    """Returns the spoken words as {"text", "start", "end"}, with times in seconds."""
    lib = _library()
    asr_path, vad_path = get_asr_models(language)
    error = ctypes.create_string_buffer(ERROR_SIZE)

    models = lib.tinyasr_load_file(
        os.fsencode(asr_path), os.fsencode(vad_path), error, ERROR_SIZE
    )
    if not models:
        raise RuntimeError(f"TinyASR could not load its models: {error.value.decode()}")
    try:
        lib.tinyasr_set_threads(models, min(4, os.cpu_count() or 1))
        file = lib.tinyasr_file_new(models, language.encode(), 0, error, ERROR_SIZE)
        if not file:
            raise RuntimeError(f"TinyASR could not start: {error.value.decode()}")
        try:
            return _run(lib, file, samples)
        finally:
            lib.tinyasr_file_free(file)
    finally:
        lib.tinyasr_free(models)


def _run(lib: ctypes.CDLL, file: int, samples: np.ndarray) -> List[Dict]:
    words: List[Dict] = []

    def drain() -> None:
        while (piece := lib.tinyasr_file_next(file)) is not None:
            for word in json.loads(piece):
                if text := word["text"].strip():
                    words.append({"text": text, "start": word["start"], "end": word["end"]})

    for offset in range(0, len(samples), CHUNK):
        chunk = np.ascontiguousarray(samples[offset : offset + CHUNK], dtype=np.float32)
        lib.tinyasr_file_push(file, chunk.ctypes.data_as(FLOATS), len(chunk))
        drain()
    lib.tinyasr_file_finish(file)
    drain()
    return words
