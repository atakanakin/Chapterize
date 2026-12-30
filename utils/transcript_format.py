from typing import Dict, List, Tuple

Turn = Tuple[float, float, int]  # start, end, speaker index

SENTENCE_ENDINGS = (".", "?", "!", "…")
MAX_PAUSE = 1.0

# Subtitle groups
GROUP_WORDS = 4
GROUP_PAUSE = 0.6
LINE_CHARS = 20  # Fits the frame width at the subtitle font size


def assign_speakers(words: List[Dict], turns: List[Turn]) -> List[Dict]:
    """Labels each word with the speaker it overlaps most, or else the nearest one."""

    def closeness(word: Dict, turn: Turn) -> float:
        # Positive: seconds of overlap. Negative: distance to the turn.
        return min(word["end"], turn[1]) - max(word["start"], turn[0])

    labelled = []
    for word in words:
        speaker = max(turns, key=lambda t: closeness(word, t))[2] if turns else 0
        labelled.append({**word, "speaker": f"SPEAKER_{speaker:02d}"})
    return labelled


def extend_short_words(words: List[Dict], min_duration: float) -> List[Dict]:
    """Keeps very short words on screen longer, without overlapping the next word."""
    extended = []
    for i, word in enumerate(words):
        end = max(word["end"], round(word["start"] + min_duration, 3))
        if i + 1 < len(words):
            end = min(end, max(word["end"], words[i + 1]["start"]))
        extended.append({**word, "end": end})
    return extended


def build_sentences(words: List[Dict]) -> List[Dict]:
    """Groups words into sentences by punctuation and pauses."""
    groups: List[List[Dict]] = []
    for word in words:
        previous = groups[-1][-1] if groups else None
        if (
            previous is None
            or previous["text"].endswith(SENTENCE_ENDINGS)
            or word["start"] - previous["end"] > MAX_PAUSE
        ):
            groups.append([])
        groups[-1].append(word)

    return [
        {
            "start": group[0]["start"],
            "end": group[-1]["end"],
            "text": " ".join(w["text"] for w in group),
        }
        for group in groups
    ]


def _fits_two_lines(words: List[Dict]) -> bool:
    lines, length = 1, 0
    for word in words:
        added = len(word["text"]) + (1 if length else 0)
        if length and length + added > LINE_CHARS:
            lines, length, added = lines + 1, 0, len(word["text"])
        length += added
    return lines <= 2


def _split_evenly(words: List[Dict], count: int) -> List[List[Dict]]:
    """Splits into count parts, with the longer ones first."""
    size, longer = divmod(len(words), count)
    parts, position = [], 0
    for i in range(count):
        end = position + size + (1 if i < longer else 0)
        parts.append(words[position:end])
        position = end
    return parts


def group_words(words: List[Dict]) -> List[List[Dict]]:
    """Groups words that are shown together: up to four, by one speaker, on two lines."""
    phrases: List[List[Dict]] = []
    for word in words:
        previous = phrases[-1][-1] if phrases else None
        if (
            previous is None
            or previous["text"].endswith(SENTENCE_ENDINGS)
            or word["start"] - previous["end"] > GROUP_PAUSE
            or word.get("speaker") != previous.get("speaker")
        ):
            phrases.append([])
        phrases[-1].append(word)

    groups = []
    for phrase in phrases:
        count = -(-len(phrase) // GROUP_WORDS)
        while count < len(phrase) and not all(
            _fits_two_lines(part) for part in _split_evenly(phrase, count)
        ):
            count += 1
        groups += _split_evenly(phrase, count)
    return groups
