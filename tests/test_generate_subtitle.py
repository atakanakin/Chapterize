import json

import pytest


@pytest.mark.parametrize(
    "language, text, expected",
    [("tr", "değişik ılık", "DEĞİŞİK ILIK"), ("en", "this is", "THIS IS")],
)
def test_uppercase_follows_the_language(tmp_path, language, text, expected):
    from service.generate_subtitle import generate_subtitle

    words = tmp_path / "w.json"
    word = {"text": text, "start": 0.0, "end": 1.0, "speaker": "SPEAKER_00"}
    words.write_text(json.dumps({"language": language, "words": [word]}), encoding="utf-8")
    generate_subtitle(words, tmp_path / "s.ass", 0.0, 1.0)
    assert (tmp_path / "s.ass").read_text(encoding="utf-8").endswith(expected)


def test_words_take_the_style_of_their_speaker(tmp_path):
    from service.generate_subtitle import generate_subtitle

    words = tmp_path / "w.json"
    spoken = [{"text": "a", "start": 10.0, "end": 11.0}, {"text": "b", "start": 11.0, "end": 12.0}]
    words.write_text(json.dumps({"language": "en", "words": spoken}), encoding="utf-8")
    turns = [(10.0, 11.0, 0), (11.0, 12.0, 1)]
    generate_subtitle(words, tmp_path / "s.ass", 10.0, 12.0, turns)
    events = (tmp_path / "s.ass").read_text(encoding="utf-8").splitlines()[-2:]
    assert [e.split(",")[3] for e in events] == ["SPEAKER_00", "SPEAKER_01"]


def test_six_speakers_get_six_colors():
    from utils.speaker_color import get_speaker_color_map

    words = [{"speaker": f"SPEAKER_0{i}"} for i in range(6)]
    _, colors = get_speaker_color_map(words)
    assert len(set(colors.values())) == 6
