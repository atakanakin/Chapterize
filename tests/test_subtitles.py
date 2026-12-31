import re

import pytest

from chapterize.models import Clip, ClipNotes, Transcript, Word
from chapterize.video.subtitles import SubtitleWriter


def subtitle(tmp_path, spoken, turns=(), language="en", swear_words=()):
    """Returns (start, end, style, text) per event, with the highlighted word in []."""
    transcript = Transcript(language, [Word(*item) for item in spoken])
    path = tmp_path / "s.ass"
    notes = ClipNotes(list(turns), frozenset(swear_words))
    SubtitleWriter().write(path, transcript, Clip("", 0, 100, 1), notes)
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Dialogue"):
            _, start, end, style, *_, text = line.split(",", 9)
            text = re.sub(r"\{\\fad[^}]*\}", "", text)
            text = re.sub(r"\{\\r\}", "]", re.sub(r"\{\\1c[^}]*\}", "[", text))
            events.append((start[5:], end[5:], style, text))
    return events


@pytest.mark.parametrize(
    "language, text, expected",
    [("tr", "değişik", "[DEĞİŞİK]"), ("tr", "ılık", "[ILIK]"), ("en", "this", "[THIS]")],
)
def test_uppercase_follows_the_language(tmp_path, language, text, expected):
    assert subtitle(tmp_path, [(text, 0, 1)], language=language)[0][3] == expected


def test_words_stay_together_while_the_spoken_one_is_highlighted(tmp_path):
    spoken = [("a", 1.0, 1.2), ("b", 1.3, 1.5), ("c", 1.5, 2.0)]
    assert subtitle(tmp_path, spoken) == [
        ("01.00", "01.30", "Speaker0", "[A] B C"),
        ("01.30", "01.50", "Speaker0", "A [B] C"),
        ("01.50", "02.00", "Speaker0", "A B [C]"),
    ]


def test_group_takes_the_color_of_its_speaker(tmp_path):
    spoken = [("a", 0.0, 1.0), ("b", 1.0, 2.0)]
    events = subtitle(tmp_path, spoken, turns=[(0.0, 1.0, 0), (1.0, 2.0, 1)])
    assert [e[2:] for e in events] == [("Speaker0", "[A]"), ("Speaker1", "[B]")]


def test_swear_words_are_masked(tmp_path):
    spoken = [("hadi", 0, 1), ("siktir", 1, 2)]
    events = subtitle(tmp_path, spoken, language="tr", swear_words=["siktir"])
    assert events[1][3] == "HADİ [S*KTİR]"


def test_speakers_have_different_colors(tmp_path):
    spoken = [(str(i), i, i + 1.0) for i in range(6)]
    subtitle(tmp_path, spoken, turns=[(i, i + 1.0, i) for i in range(6)])
    styles = re.findall(r"^Style: .*$", (tmp_path / "s.ass").read_text(), re.MULTILINE)
    assert len({style.split(",")[3] for style in styles}) == 6


def test_clip_without_words_has_no_subtitles(tmp_path):
    subtitles = tmp_path / "s.ass"
    empty = Transcript("tr", [])
    assert not SubtitleWriter().write(subtitles, empty, Clip("", 0, 1, 1), ClipNotes())
    assert not subtitles.exists()
