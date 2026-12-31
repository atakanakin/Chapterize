"""Picks the fastest H.264 encoder that works on this machine."""

import logging
import shutil
import subprocess
from functools import cache
from typing import Callable, List, Tuple

from chapterize.media import FFMPEG

log = logging.getLogger(__name__)

# Fastest first. Hardware encoders are much quicker and leave the CPU free.
HARDWARE_ENCODERS = [
    ["-c:v", "h264_videotoolbox", "-q:v", "65"],  # Apple Silicon
    ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"],  # NVIDIA
]
SOFTWARE_ENCODER = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
LIGHT_SOFTWARE_ENCODER = ["-c:v", "libx264", "-preset", "superfast", "-crf", "20"]


def encoder_works(ffmpeg: str, encoder: List[str]) -> bool:
    """Encodes a few frames, since a listed encoder may still lack its hardware."""
    source = ["-f", "lavfi", "-i", "color=size=1080x1920:duration=0.1"]
    output = ["-pix_fmt", "yuv420p", *encoder, "-f", "null", "-"]
    cmd = [ffmpeg, "-v", "error", *source, *output]
    return subprocess.run(cmd, capture_output=True).returncode == 0


def choose_encoder(
    ffmpegs: List[str],
    encoders: List[List[str]],
    works: Callable[[str, List[str]], bool],
) -> Tuple[str, List[str]]:
    for encoder in encoders:
        for ffmpeg in ffmpegs:
            if works(ffmpeg, encoder):
                return ffmpeg, encoder
    raise RuntimeError("No working H.264 encoder found")


def _burns_subtitles(ffmpeg: str) -> bool:
    cmd = [ffmpeg, "-hide_banner", "-filters"]
    return " ass " in subprocess.run(cmd, capture_output=True, text=True).stdout


@cache
def get_encoder(light: bool = False) -> Tuple[str, List[str]]:
    """
    Returns the ffmpeg executable to use and its encoder arguments.

    light: spend less CPU when only software encoding is available.
    """
    # The bundled build always has libass. The system one may know more encoders.
    candidates = [FFMPEG, shutil.which("ffmpeg")]
    ffmpegs = [path for path in candidates if path and _burns_subtitles(path)]
    software = LIGHT_SOFTWARE_ENCODER if light else SOFTWARE_ENCODER
    encoders = [*HARDWARE_ENCODERS, software]
    ffmpeg, encoder = choose_encoder(ffmpegs, encoders, encoder_works)
    log.info("Video encoder: %s", encoder[1])
    return ffmpeg, encoder
