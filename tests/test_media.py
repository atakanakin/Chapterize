import subprocess

import numpy as np
import pytest
from imageio_ffmpeg import get_ffmpeg_exe


@pytest.fixture
def tone(tmp_path):
    """One second of silence, then one second of tone."""
    path = tmp_path / "tone.wav"
    graph = "sine=frequency=440:duration=2,volume=0:enable='lt(t,1)'"
    cmd = [get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", graph, "-ar", "44100", path]
    subprocess.run(cmd, check=True)
    return path


def test_samples_can_be_read_from_a_time_range(tone):
    from utils.media import load_samples

    assert len(load_samples(tone, 0.25, 0.75)) == 8000
    assert np.abs(load_samples(tone, 0.25, 0.75)).max() < 0.01
    assert np.abs(load_samples(tone, 1.25, 1.75)).max() > 0.05


def test_streamed_samples_equal_the_whole_file(tone):
    from utils.media import load_samples, stream_samples

    chunks = list(stream_samples(tone, chunk_seconds=0.3))
    assert max(len(c) for c in chunks) == 4800
    assert np.array_equal(np.concatenate(chunks), load_samples(tone, 0, 2))


def test_unreadable_media_is_an_error(tmp_path):
    from utils.media import stream_samples

    broken = tmp_path / "broken.mp4"
    broken.write_text("nope")
    with pytest.raises(RuntimeError, match="broken.mp4"):
        list(stream_samples(broken))
