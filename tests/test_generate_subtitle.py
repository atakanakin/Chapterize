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
