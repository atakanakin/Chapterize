import subprocess

import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from domain.paths import Paths


@pytest.fixture
def data_root(tmp_path):
    old = Paths._root
    Paths.configure(tmp_path / "data")
    yield tmp_path / "data"
    Paths.configure(old)


def test_cleanup_creates_missing_data_dir(data_root):
    from utils.cleanup import cleanup_data_dir

    cleanup_data_dir()
    assert data_root.is_dir()


def test_frames_are_jpegs_spread_over_the_video(data_root, tmp_path):
    from utils.extract_frames import extract_frames

    video = tmp_path / "v.mp4"
    # Turns from black to white at 5 of 10 seconds.
    graph = "color=black:size=64x36:rate=10:duration=10,drawbox=color=white:t=fill:enable='gte(t,5)'"
    cmd = [get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", graph, video]
    subprocess.run(cmd, check=True)

    frames = [Image.open(path) for path in extract_frames(video, frame_count=3)]

    assert [f.format for f in frames] == ["JPEG"] * 3
    brightness = [f.convert("L").getpixel((30, 18)) for f in frames]
    assert brightness[0] < 50 and brightness[2] > 200
