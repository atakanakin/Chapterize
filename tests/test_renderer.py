import subprocess

import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from chapterize.media import probe
from chapterize.models import Box, Clip, ClipNotes, Transcript, Word
from chapterize.video.renderer import Renderer
from chapterize.video.subtitles import SubtitleWriter

FFMPEG = [get_ffmpeg_exe(), "-v", "error", "-y"]
BLUE, WHITE, RED = ("low", "low", "high"), ("high",) * 3, ("high", "low", "low")


@pytest.fixture
def source(tmp_path):
    """Three seconds, one keyframe: blue, turning white at 2s, with a red box top left."""
    video, audio = tmp_path / "v.mp4", tmp_path / "a.mp3"
    graph = (
        "color=blue:size=640x360:rate=30:duration=3,"
        "drawbox=color=white:t=fill:enable='gte(t,2)',"
        "drawbox=w=160:h=90:color=red:t=fill"
    )
    encode = ["-c:v", "libx264", "-g", "300", "-pix_fmt", "yuv420p"]
    subprocess.run([*FFMPEG, "-f", "lavfi", "-i", graph, *encode, video], check=True)
    subprocess.run([*FFMPEG, "-f", "lavfi", "-i", "sine=duration=3", audio], check=True)
    return video, audio


def render(source, start, end, subtitles=None, **options):
    video, audio = source
    out = video.with_name("o.mp4")
    Renderer(video, **options).render(audio, Clip("", start, end, 1), out, subtitles)
    return out


def write_subtitles(path, text):
    transcript = Transcript("tr", [Word(text, 0.0, 1.0)])
    SubtitleWriter().write(path, transcript, Clip("", 0, 1, 1), ClipNotes())
    return path


def frame(video, time):
    path = video.with_suffix(".png")
    cmd = [*FFMPEG, "-ss", str(time), "-i", video, "-frames:v", "1", path]
    subprocess.run(cmd, check=True)
    return Image.open(path).convert("RGB")


def pixel(video, time, position):
    levels = frame(video, time).getpixel(position)
    return tuple("high" if c > 170 else "low" if c < 90 else "mid" for c in levels)


def text_area(video):
    # The source is blue here, so only the white text has a strong red channel.
    red = frame(video, 0.5).getchannel("R")
    return red.point(lambda value: 255 if value > 150 else 0).getbbox()


@pytest.mark.parametrize("light", [False, True])
def test_short_is_always_1080x1920_with_audio_and_exact_length(source, light):
    out = render(source, 0.5, 1.5, light=light)

    info = subprocess.run([get_ffmpeg_exe(), "-i", out], capture_output=True, text=True).stderr
    assert "Video: h264" in info and "Audio: aac" in info
    width, height, duration = probe(out)
    assert (width, height) == (1080, 1920)
    assert duration == pytest.approx(1.0, abs=0.07)


def test_short_starts_at_the_requested_frame_not_the_keyframe(source):
    out = render(source, 1.8, 2.8)
    assert pixel(out, 0.1, (540, 960)) == BLUE
    assert pixel(out, 0.3, (540, 960)) == WHITE


def test_facecam_fills_the_top_and_content_the_bottom(source):
    out = render(source, 0, 1, facecam=Box(0, 0, 0.25, 0.25))
    assert pixel(out, 0.5, (540, 360)) == RED
    assert pixel(out, 0.5, (540, 1500)) == BLUE


def test_subtitle_sits_halfway_between_the_center_and_the_bottom(source, tmp_path):
    out = render(source, 0, 1, write_subtitles(tmp_path / "s.ass", "HHHH"))
    _, top, _, bottom = text_area(out)
    assert (top + bottom) / 2 == pytest.approx(1440, abs=30)


def test_subtitles_can_be_in_any_folder(source, tmp_path):
    folder = tmp_path / "Ali'nin: 'şey' [1], klasörü;\\"
    folder.mkdir()
    out = render(source, 0, 1, write_subtitles(folder / "s.ass", "şöyle"))
    assert text_area(out)


def test_clip_without_subtitles_is_rendered(source):
    assert text_area(render(source, 0, 1)) is None
