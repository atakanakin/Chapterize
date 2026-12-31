import io
import subprocess

import numpy as np
import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image


@pytest.fixture
def tone(tmp_path):
    """One second of silence, then one second of tone."""
    path = tmp_path / "tone.wav"
    graph = "sine=frequency=440:duration=2,volume=0:enable='lt(t,1)'"
    cmd = [get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", graph, "-ar", "44100", path]
    subprocess.run(cmd, check=True)
    return path


def test_streamed_samples_cover_the_whole_file(tone):
    from chapterize.media import stream_samples

    chunks = list(stream_samples(tone, chunk_seconds=0.3))
    samples = np.concatenate(chunks)
    assert max(len(c) for c in chunks) == 4800
    assert len(samples) == 2 * 16000
    assert np.abs(samples[:15000]).max() < 0.01 and np.abs(samples[17000:]).max() > 0.05


def test_audio_clip_is_a_small_mp3_of_the_time_range(tone, tmp_path):
    from chapterize.media import encode_audio_clip, stream_samples

    clip = tmp_path / "clip.mp3"
    clip.write_bytes(encode_audio_clip(tone, 1.0, 1.5))
    samples = np.concatenate(list(stream_samples(clip)))
    assert clip.stat().st_size < 10_000
    assert len(samples) / 16000 == pytest.approx(0.5, abs=0.1)
    assert np.abs(samples).max() > 0.05


def test_unreadable_media_is_an_error(tmp_path):
    from chapterize.media import stream_samples

    broken = tmp_path / "broken.mp4"
    broken.write_text("nope")
    with pytest.raises(RuntimeError, match="broken.mp4"):
        list(stream_samples(broken))


def test_frames_are_jpegs_spread_over_the_video(tmp_path):
    from chapterize.media import grab_frames

    video = tmp_path / "v.mp4"
    # Turns from black to white at 5 of 10 seconds.
    graph = "color=black:size=64x36:rate=10:duration=10,drawbox=color=white:t=fill:enable='gte(t,5)'"
    cmd = [get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", graph, video]
    subprocess.run(cmd, check=True)

    frames = [Image.open(io.BytesIO(data)) for data in grab_frames(video, 3)]

    assert [f.format for f in frames] == ["JPEG"] * 3
    brightness = [f.convert("L").getpixel((30, 18)) for f in frames]
    assert brightness[0] < 50 and brightness[2] > 200
