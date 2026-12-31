import pytest

from chapterize.sources import open_source
from chapterize.sources.youtube import find_video_ids


@pytest.mark.parametrize(
    "link",
    [
        "https://www.youtube.com/watch?v=8XQIrFtAZ0k",
        "https://www.youtube.com/watch?app=desktop&v=8XQIrFtAZ0k&t=12s",
        "https://m.youtube.com/watch?v=8XQIrFtAZ0k&list=PL123",
        "https://youtu.be/8XQIrFtAZ0k?si=abc",
        "youtube.com/shorts/8XQIrFtAZ0k",
        "https://www.youtube.com/live/8XQIrFtAZ0k?feature=share",
    ],
)
def test_youtube_links_lead_to_the_same_video(link):
    source = open_source(link)
    assert source.id == "8XQIrFtAZ0k"
    assert source.url == "https://www.youtube.com/watch?v=8XQIrFtAZ0k"


@pytest.mark.parametrize(
    "text", ["https://www.youtube.com/@kanal", "https://example.com/v.mp4", "yok.mp4", ""]
)
def test_anything_else_is_refused(text):
    with pytest.raises(ValueError):
        open_source(text)


def test_links_are_found_anywhere_in_a_text():
    text = (
        "şuna bak https://youtu.be/8XQIrFtAZ0k?si=x ve https://example.com\n"
        "(https://www.youtube.com/watch?v=9bgHBcUaQZ4), youtu.be/8XQIrFtAZ0k"
    )
    assert find_video_ids(text) == ["8XQIrFtAZ0k", "9bgHBcUaQZ4"]
    assert find_video_ids("merhaba") == []


def test_local_file_is_used_in_place_under_a_safe_name(tmp_path):
    file = tmp_path / "Yayın'ın 1. bölümü.mp4"
    file.write_bytes(b"video")
    source = open_source(str(file))
    assert source.id == "Yayın_ın_1_bölümü"
    assert source.audio(tmp_path) == source.video(tmp_path) == file.resolve()
