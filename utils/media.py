"""Media access through the ffmpeg bundled with imageio-ffmpeg, so none has to be installed."""

import subprocess
from pathlib import Path
from typing import Iterator, List, Tuple

import imageio_ffmpeg
import numpy as np

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_RATE = 16000


def probe(path: Path) -> Tuple[int, int, float]:
    """Returns the width, height and duration in seconds of a video."""
    reader = imageio_ffmpeg.read_frames(str(path))
    try:
        info = next(reader)
    finally:
        reader.close()
    return (*info["size"], info["duration"])


def _decode_command(path: Path, clip: List[str]) -> List[str]:
    """Decodes any audio to the 16 kHz mono float samples the speech models expect."""
    cmd = [FFMPEG, "-v", "error", "-nostdin", *clip, "-i", str(path), "-map", "0:a:0"]
    return [*cmd, "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]


def load_samples(path: Path, start: float, end: float) -> np.ndarray:
    clip = ["-ss", str(start), "-t", str(end - start)]
    result = subprocess.run(
        _decode_command(path, clip), stdout=subprocess.PIPE, check=True
    )
    return np.frombuffer(result.stdout, dtype=np.float32)


def stream_samples(path: Path, chunk_seconds: float = 10) -> Iterator[np.ndarray]:
    """Yields the audio piece by piece, so long recordings do not fill the memory."""
    size = int(chunk_seconds * SAMPLE_RATE) * 4
    with subprocess.Popen(_decode_command(path, []), stdout=subprocess.PIPE) as process:
        while chunk := process.stdout.read(size):
            yield np.frombuffer(chunk, dtype=np.float32)
    if process.returncode != 0:
        raise RuntimeError(f"Could not read the audio of {path}")
