import subprocess
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000


def load_samples(audio_path: Path) -> np.ndarray:
    """Decodes any audio file to the 16 kHz mono float samples the models expect."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(audio_path)]
    cmd += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, check=True)
    return np.frombuffer(result.stdout, dtype=np.float32)
