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


def _decode_command(path: Path) -> List[str]:
    """Decodes any audio to the 16 kHz mono float samples the speech models expect."""
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0"]
    return [*cmd, "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]


def encode_audio_clip(path: Path, start: float, end: float) -> bytes:
    """Returns a time range as a small mono MP3."""
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-ss", str(start), "-t", str(end - start)]
    cmd += ["-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE)]
    cmd += ["-b:a", "64k", "-f", "mp3", "-"]
    return subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout


def grab_frames(path: Path, count: int) -> List[bytes]:
    """Returns JPEG frames spread evenly over the middle 60% of a video."""
    duration = probe(path)[2]
    frames = []
    for i in range(count):
        time = duration * (0.2 + 0.6 * (i + 0.5) / count)
        cmd = [FFMPEG, "-v", "error", "-nostdin", "-ss", str(time), "-i", str(path)]
        cmd += ["-frames:v", "1", "-q:v", "2", "-c:v", "mjpeg", "-f", "image2pipe", "-"]
        frames.append(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout)
    return frames


def stream_samples(path: Path, chunk_seconds: float = 10) -> Iterator[np.ndarray]:
    """Yields the audio piece by piece, so long recordings do not fill the memory."""
    size = int(chunk_seconds * SAMPLE_RATE) * 4
    with subprocess.Popen(_decode_command(path), stdout=subprocess.PIPE) as process:
        while chunk := process.stdout.read(size):
            yield np.frombuffer(chunk, dtype=np.float32)
    if process.returncode != 0:
        raise RuntimeError(f"Could not read the audio of {path}")
