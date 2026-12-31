from chapterize.models import Word
from chapterize.video.word_groups import SpokenWord, assign_speakers, group_words


def test_word_gets_speaker_with_largest_overlap():
    words = [Word("selam", 0.0, 1.0), Word("merhaba", 1.8, 3.0)]
    turns = [(0.0, 2.0, 0), (2.0, 4.0, 1)]
    assert [w.speaker for w in assign_speakers(words, turns)] == [0, 1]


def test_word_outside_every_turn_gets_nearest_speaker():
    turns = [(0.0, 2.0, 0), (5.0, 6.0, 1)]
    assert assign_speakers([Word("ee", 4.5, 4.7)], turns)[0].speaker == 1


def test_words_default_to_first_speaker_without_turns():
    assert assign_speakers([Word("a", 0, 1)], [])[0].speaker == 0


def groups(words):
    return [" ".join(w.text for w in group) for group in group_words(words)]


def spoken(text):
    return [SpokenWord(t, i * 0.3, i * 0.3 + 0.3) for i, t in enumerate(text.split())]


def test_groups_are_even_and_have_at_most_four_words():
    assert groups(spoken("a b c d")) == ["a b c d"]
    assert groups(spoken("a b c d e")) == ["a b c", "d e"]
    assert groups(spoken("a b c d e f g h i")) == ["a b c", "d e f", "g h i"]


def test_group_ends_with_the_sentence():
    assert groups(spoken("a b. c d e")) == ["a b.", "c d e"]


def test_group_ends_at_a_pause_or_another_speaker():
    pause = [SpokenWord("a", 0, 1), SpokenWord("b", 2, 3)]
    assert groups(pause) == ["a", "b"]
    speakers = [SpokenWord("a", 0, 1, 0), SpokenWord("b", 1, 2, 1)]
    assert groups(speakers) == ["a", "b"]


def test_long_words_are_split_to_fit_two_lines():
    long = "değerlendirebilirsiniz"
    assert groups(spoken(f"{long} {long} {long} {long}")) == [f"{long} {long}"] * 2

