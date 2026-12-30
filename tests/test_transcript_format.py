def word(text, start, end, speaker=None):
    w = {"text": text, "start": start, "end": end}
    if speaker:
        w["speaker"] = speaker
    return w


def test_word_gets_speaker_with_largest_overlap():
    from utils.transcript_format import assign_speakers

    words = [word("selam", 0.0, 1.0), word("merhaba", 1.8, 3.0)]
    turns = [(0.0, 2.0, 0), (2.0, 4.0, 1)]
    result = assign_speakers(words, turns)
    assert [w["speaker"] for w in result] == ["SPEAKER_00", "SPEAKER_01"]


def test_word_outside_every_turn_gets_nearest_speaker():
    from utils.transcript_format import assign_speakers

    result = assign_speakers([word("ee", 4.5, 4.7)], [(0.0, 2.0, 0), (5.0, 6.0, 1)])
    assert result[0]["speaker"] == "SPEAKER_01"


def test_words_default_to_first_speaker_without_turns():
    from utils.transcript_format import assign_speakers

    assert assign_speakers([word("a", 0, 1)], [])[0]["speaker"] == "SPEAKER_00"


def test_sentences_split_on_final_punctuation():
    from utils.transcript_format import build_sentences

    words = [
        word("Nasılsın", 0.0, 0.5),
        word("abi?", 0.5, 1.0),
        word("İyiyim.", 1.1, 1.6),
    ]
    assert build_sentences(words) == [
        {"start": 0.0, "end": 1.0, "text": "Nasılsın abi?"},
        {"start": 1.1, "end": 1.6, "text": "İyiyim."},
    ]


def test_sentences_split_on_long_pause():
    from utils.transcript_format import build_sentences

    words = [word("bir", 0, 1), word("iki", 3, 4)]
    assert [s["text"] for s in build_sentences(words)] == ["bir", "iki"]


def test_short_word_stays_visible_without_covering_the_next():
    from utils.transcript_format import extend_short_words

    words = [word("bir", 2.68, 2.72), word("o", 3.0, 3.04), word("an", 3.1, 3.6)]
    assert [w["end"] for w in extend_short_words(words, 0.2)] == [2.88, 3.1, 3.6]


def groups(words):
    from utils.transcript_format import group_words

    return [" ".join(w["text"] for w in group) for group in group_words(words)]


def spoken(text):
    return [word(t, i * 0.3, i * 0.3 + 0.3) for i, t in enumerate(text.split())]


def test_groups_are_even_and_have_at_most_four_words():
    assert groups(spoken("a b c d")) == ["a b c d"]
    assert groups(spoken("a b c d e")) == ["a b c", "d e"]
    assert groups(spoken("a b c d e f g h i")) == ["a b c", "d e f", "g h i"]


def test_group_ends_with_the_sentence():
    assert groups(spoken("a b. c d e")) == ["a b.", "c d e"]


def test_group_ends_at_a_pause_or_another_speaker():
    pause = [word("a", 0, 1), word("b", 2, 3)]
    assert groups(pause) == ["a", "b"]
    speakers = [word("a", 0, 1, "SPEAKER_00"), word("b", 1, 2, "SPEAKER_01")]
    assert groups(speakers) == ["a", "b"]


def test_long_words_are_split_to_fit_two_lines():
    long = "değerlendirebilirsiniz"
    assert groups(spoken(f"{long} {long} {long} {long}")) == [f"{long} {long}"] * 2

