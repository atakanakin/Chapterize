from chapterize.models import Clip, Transcript, Word


def test_sentences_split_on_final_punctuation():
    words = [Word("Nasılsın", 0.0, 0.5), Word("abi?", 0.5, 1.0), Word("İyiyim.", 1.1, 1.6)]
    assert Transcript("tr", words).sentences == [
        Word("Nasılsın abi?", 0.0, 1.0),
        Word("İyiyim.", 1.1, 1.6),
    ]


def test_sentences_split_on_long_pause():
    words = [Word("bir", 0, 1), Word("iki", 3, 4)]
    assert [s.text for s in Transcript("tr", words).sentences] == ["bir", "iki"]


def test_clip_holds_only_whole_words():
    words = [Word("a", 0, 1), Word("b", 1, 2), Word("c", 2, 3)]
    assert Clip("", 0.5, 2.5, 1).within(words) == [Word("b", 1, 2)]
