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
        word("Nasılsın", 0.0, 0.5, "SPEAKER_00"),
        word("abi?", 0.5, 1.0, "SPEAKER_00"),
        word("İyiyim.", 1.1, 1.6, "SPEAKER_00"),
    ]
    assert build_sentences(words) == [
        {"start": 0.0, "end": 1.0, "text": "Nasılsın abi?", "speaker": "SPEAKER_00"},
        {"start": 1.1, "end": 1.6, "text": "İyiyim.", "speaker": "SPEAKER_00"},
    ]


def test_sentences_split_when_speaker_changes():
    from utils.transcript_format import build_sentences

    words = [word("evet", 0, 1, "SPEAKER_00"), word("hayır", 1, 2, "SPEAKER_01")]
    assert [s["speaker"] for s in build_sentences(words)] == ["SPEAKER_00", "SPEAKER_01"]


def test_sentences_split_on_long_pause():
    from utils.transcript_format import build_sentences

    words = [word("bir", 0, 1, "SPEAKER_00"), word("iki", 3, 4, "SPEAKER_00")]
    assert [s["text"] for s in build_sentences(words)] == ["bir", "iki"]


def test_short_word_stays_visible_without_covering_the_next():
    from utils.transcript_format import extend_short_words

    words = [word("bir", 2.68, 2.72), word("o", 3.0, 3.04), word("an", 3.1, 3.6)]
    assert [w["end"] for w in extend_short_words(words, 0.2)] == [2.88, 3.1, 3.6]
