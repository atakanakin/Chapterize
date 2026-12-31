import pytest

from chapterize.video.swearing import mask


@pytest.mark.parametrize(
    "text, expected",
    [
        ("amına", "am*na"),
        ("Siktir!", "S*ktir!"),
        ("SİKTİR", "S*KTİR"),
        ("fuck,", "f*ck,"),
        ("orospu", "or*spu"),
        ("amk", "a*k"),
        ("göt", "g*t"),
        ("aq", "a*"),
    ],
)
def test_one_letter_becomes_a_star(text, expected):
    assert mask(text, {text.strip("!,")}, "tr") == expected


def test_other_words_are_untouched():
    assert mask("amaca", {"amına"}, "tr") == "amaca"


@pytest.mark.parametrize("listed", ["SİKTİR", "siktir", "Siktir!", " siktir "])
def test_case_and_punctuation_do_not_matter(listed):
    assert mask("Siktir,", {listed}, "tr") == "S*ktir,"


def test_every_word_of_a_listed_phrase_is_masked():
    assert mask("koyayım", {"amına koyayım"}, "tr") == "k*yayım"


def test_only_the_swear_words_of_a_longer_text_change():
    assert mask("hadi siktir git", {"siktir"}, "tr") == "hadi s*ktir git"


def test_empty_list_masks_nothing():
    assert mask("...", {"..."}, "tr") == "..."
    assert mask("siktir", set(), "tr") == "siktir"
