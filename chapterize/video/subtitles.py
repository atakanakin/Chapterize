from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from chapterize.models import Clip, ClipNotes, Transcript
from chapterize.video.swearing import mask
from chapterize.video.word_groups import SpokenWord, assign_speakers, group_words

# &H[transparency][blue][green][red], from the most to the least talkative speaker
SPEAKER_COLORS = [
    "&H20FFFFFF",  # White
    "&H2032C9FF",  # Gold
    "&H206060FF",  # Pastel red
    "&H20FFC080",  # Sky blue
    "&H2080F080",  # Light green
    "&H20F090D0",  # Lavender
]
OTHER_COLOR = SPEAKER_COLORS[0]

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, \
BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, \
BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{events}
"""


@dataclass(frozen=True)
class SubtitleStyle:
    font_name: str = "Montserrat Black"
    font_size: int = 90
    outline: int = 3
    shadow: int = 1
    side_margin: int = 40
    # Puts the text halfway between the center and the bottom
    bottom_margin: int = 425
    waiting_brightness: float = 0.8  # Of the words around the spoken one
    fade_ms: int = 50


def _time(seconds: float) -> str:
    minutes, seconds = divmod(seconds, 60)
    return f"{int(minutes // 60)}:{int(minutes % 60):02d}:{seconds:05.2f}"


def _dim(color: str, brightness: float) -> str:
    """Darkens an &HAABBGGRR color and keeps its transparency."""
    channels = [int(color[i : i + 2], 16) for i in (4, 6, 8)]
    return color[:4] + "".join(f"{round(c * brightness):02X}" for c in channels)


def _upper(text: str, language: str) -> str:
    if language in ("tr", "az"):
        text = text.replace("i", "İ")
    return text.upper()


def _speaker_colors(words: List[SpokenWord]) -> Dict[int, str]:
    ranking = Counter(w.speaker for w in words).most_common()
    return {
        speaker: SPEAKER_COLORS[i] if i < len(SPEAKER_COLORS) else OTHER_COLOR
        for i, (speaker, _) in enumerate(ranking)
    }


class SubtitleWriter:
    """
    Writes the subtitles of a clip as an .ass file.

    A few words are shown together in the color of their speaker, with the spoken
    one slightly brighter.
    """

    def __init__(self, style: SubtitleStyle = SubtitleStyle()):
        self._style = style

    def write(
        self, path: Path, transcript: Transcript, clip: Clip, notes: ClipNotes
    ) -> bool:
        """Returns False, and writes nothing, for a clip without words."""
        words = assign_speakers(clip.within(transcript.words), notes.turns)
        if not words:
            return False
        colors = _speaker_colors(words)
        language = transcript.language
        events = []
        for group in group_words(words):
            masked = [mask(w.text, notes.swear_words, language) for w in group]
            texts = [_upper(text, language) for text in masked]
            events += self._events(group, texts, colors, clip.start)
        styles = [self._style_line(*item) for item in colors.items()]
        content = HEADER.format(styles="\n".join(styles), events="\n".join(events))
        path.write_text(content, encoding="utf-8")
        return True

    def _style_line(self, speaker: int, color: str) -> str:
        s = self._style
        return (
            f"Style: Speaker{speaker},{s.font_name},{s.font_size},"
            f"{_dim(color, s.waiting_brightness)},&H000000FF,&H00000000,&H00000000,"
            f"0,0,0,0,100,100,0,0,1,{s.outline},{s.shadow},"
            f"2,{s.side_margin},{s.side_margin},{s.bottom_margin},1"
        )

    def _events(
        self,
        group: List[SpokenWord],
        texts: List[str],
        colors: Dict[int, str],
        clip_start: float,
    ) -> List[str]:
        """One event per word: the whole group, with that word highlighted."""
        speaker = group[0].speaker
        highlight = f"{{\\1c&H{colors[speaker][4:]}&}}"
        fade = self._style.fade_ms
        events = []
        for i, word in enumerate(group):
            # The group stays on screen until its last word ends.
            is_last = i == len(group) - 1
            end = word.end if is_last else group[i + 1].start
            line = [*texts[:i], f"{highlight}{texts[i]}{{\\r}}", *texts[i + 1 :]]
            events.append(
                f"Dialogue: 0,{_time(word.start - clip_start)},{_time(end - clip_start)},"
                f"Speaker{speaker},,0,0,0,,"
                f"{{\\fad({fade * (i == 0)},{fade * is_last})}}{' '.join(line)}"
            )
        return events
