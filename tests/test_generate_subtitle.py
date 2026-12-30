import json
import re

import pytest


def subtitle(tmp_path, spoken, turns=None, language="en"):
    """Returns (start, end, style, text) per event, with the highlighted word in []."""
    from service.generate_subtitle import generate_subtitle

    words = tmp_path / "w.json"
    items = [{"text": t, "start": a, "end": b} for t, a, b in spoken]
    words.write_text(json.dumps({"language": language, "words": items}), encoding="utf-8")
    generate_subtitle(words, tmp_path / "s.ass", 0.0, 100.0, turns)
    events = []
    for line in (tmp_path / "s.ass").read_text(encoding="utf-8").splitlines():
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
        ("01.00", "01.30", "SPEAKER_00", "[A] B C"),
        ("01.30", "01.50", "SPEAKER_00", "A [B] C"),
        ("01.50", "02.00", "SPEAKER_00", "A B [C]"),
    ]


def test_group_takes_the_color_of_its_speaker(tmp_path):
    spoken = [("a", 0.0, 1.0), ("b", 1.0, 2.0)]
    events = subtitle(tmp_path, spoken, turns=[(0.0, 1.0, 0), (1.0, 2.0, 1)])
    assert [e[2:] for e in events] == [("SPEAKER_00", "[A]"), ("SPEAKER_01", "[B]")]


def test_six_speakers_get_six_colors():
    from utils.speaker_color import get_speaker_color_map

    words = [{"speaker": f"SPEAKER_0{i}"} for i in range(6)]
    _, colors = get_speaker_color_map(words)
    assert len(set(colors.values())) == 6
