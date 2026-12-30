import subprocess

from PIL import Image


def test_burned_subtitle_is_visible(tmp_path):
    from domain.video import Video
    from service.generate_subtitle import generate_subtitle

    words = tmp_path / "w.json"
    words.write_text(
        '{"words": [{"text": "şöyle", "start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"}]}',
        encoding="utf-8",
    )
    subtitle, clip = tmp_path / "s.ass", tmp_path / "black.mp4"
    generate_subtitle(words, subtitle, 0.0, 1.0)
    ffmpeg = ["ffmpeg", "-v", "error", "-y"]
    source = ["-f", "lavfi", "-i", "color=black:size=270x480:duration=1"]
    subprocess.run([*ffmpeg, *source, "-pix_fmt", "yuv420p", clip], check=True)

    burned = Video(clip).burn_in_subtitle(subtitle, tmp_path / "out.mp4")

    frame = tmp_path / "frame.png"
    subprocess.run([*ffmpeg, "-ss", "0.5", "-i", burned.path, "-frames:v", "1", frame], check=True)
    assert Image.open(frame).convert("L").getextrema()[1] > 180
