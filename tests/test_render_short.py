import json
import subprocess

import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

FFMPEG = [get_ffmpeg_exe(), "-v", "error", "-y"]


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


def pixel(video, time, position):
    frame = video.with_suffix(".png")
    cmd = [*FFMPEG, "-ss", str(time), "-i", video, "-frames:v", "1", frame]
    subprocess.run(cmd, check=True)
    r, g, b = Image.open(frame).convert("RGB").getpixel(position)
    return tuple("high" if c > 170 else "low" if c < 90 else "mid" for c in (r, g, b))


BLUE, WHITE, RED = ("low", "low", "high"), ("high",) * 3, ("high", "low", "low")


def test_short_is_vertical_with_audio_and_exact_length(source, tmp_path):
    from domain.video import Video
    from utils.media import probe

    out = Video(source[0]).render_short(source[1], 0.5, 1.5, tmp_path / "o.mp4")

    info = subprocess.run([get_ffmpeg_exe(), "-i", out], capture_output=True, text=True).stderr
    assert "Video: h264" in info and "Audio: aac" in info
    width, height, duration = probe(out)
    assert (width, height) == (1080, 1920)
    assert duration == pytest.approx(1.0, abs=0.07)


def test_light_short_has_the_same_size(source, tmp_path):
    from domain.video import Video
    from utils.media import probe

    video = Video(source[0], light=True)
    out = video.render_short(source[1], 0, 1, tmp_path / "o.mp4")
    assert probe(out)[:2] == (1080, 1920)


def test_short_starts_at_the_requested_frame_not_the_keyframe(source, tmp_path):
    from domain.video import Video

    out = Video(source[0]).render_short(source[1], 1.8, 2.8, tmp_path / "o.mp4")
    assert pixel(out, 0.1, (540, 960)) == BLUE
    assert pixel(out, 0.3, (540, 960)) == WHITE


def test_streamer_fills_the_top_and_content_the_bottom(source, tmp_path):
    from domain.video import Video
    from model.streamer import StreamerBBox

    video = Video(source[0], streamer_bbox=StreamerBBox(0, 0, 0.25, 0.25))
    out = video.render_short(source[1], 0, 1, tmp_path / "o.mp4")
    assert pixel(out, 0.5, (540, 360)) == RED
    assert pixel(out, 0.5, (540, 1500)) == BLUE


def test_subtitle_is_burned_in(source, tmp_path):
    from domain.video import Video
    from service.generate_subtitle import generate_subtitle

    words, subtitle = tmp_path / "w.json", tmp_path / "s.ass"
    word = {"text": "şöyle", "start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"}
    words.write_text(json.dumps({"language": "tr", "words": [word]}), encoding="utf-8")
    generate_subtitle(words, subtitle, 0.0, 1.0)

    out = Video(source[0]).render_short(source[1], 0, 1, tmp_path / "o.mp4", subtitle)
    pixel(out, 0.5, (0, 0))
    area = Image.open(out.with_suffix(".png")).convert("RGB").crop((200, 1340, 880, 1540))
    assert area.getchannel("R").getextrema()[1] > 170


def test_clip_without_words_renders_without_subtitles(source, tmp_path):
    from domain.video import Video

    missing = tmp_path / "missing.ass"
    out = Video(source[0]).render_short(source[1], 0, 1, tmp_path / "o.mp4", missing)
    assert pixel(out, 0.5, (540, 960)) == BLUE


def test_subtitle_sits_halfway_between_the_center_and_the_bottom(source, tmp_path):
    from domain.video import Video
    from service.generate_subtitle import generate_subtitle

    words = tmp_path / "w.json"
    word = {"text": "HHHH", "start": 0.0, "end": 1.0}
    words.write_text(json.dumps({"language": "en", "words": [word]}))
    generate_subtitle(words, tmp_path / "s.ass", 0.0, 1.0)
    out = Video(source[0]).render_short(
        source[1], 0, 1, tmp_path / "o.mp4", tmp_path / "s.ass"
    )

    frame = tmp_path / "f.png"
    cmd = [*FFMPEG, "-ss", "0.5", "-i", out, "-frames:v", "1", frame]
    subprocess.run(cmd, check=True)
    # The source is blue here, so only the white text has a strong red channel.
    _, top, _, bottom = Image.open(frame).convert("RGB").getchannel("R").point(
        lambda red: 255 if red > 150 else 0
    ).getbbox()
    assert (top + bottom) / 2 == pytest.approx(1440, abs=30)
