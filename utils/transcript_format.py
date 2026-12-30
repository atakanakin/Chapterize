from typing import Dict, List, Tuple

Turn = Tuple[float, float, int]  # start, end, speaker index

SENTENCE_ENDINGS = (".", "?", "!", "…")
MAX_PAUSE = 1.0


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
    """Groups words into sentences by punctuation, speaker changes and pauses."""
    groups: List[List[Dict]] = []
    for word in words:
        previous = groups[-1][-1] if groups else None
        if (
            previous is None
            or previous["text"].endswith(SENTENCE_ENDINGS)
            or previous["speaker"] != word["speaker"]
            or word["start"] - previous["end"] > MAX_PAUSE
        ):
            groups.append([])
        groups[-1].append(word)

    return [
        {
            "start": group[0]["start"],
            "end": group[-1]["end"],
            "text": " ".join(w["text"] for w in group),
            "speaker": group[0]["speaker"],
        }
        for group in groups
    ]
