from pathlib import Path
from typing import List, Optional
import json

from model.subtitle_style import ASSStyle
from utils.ass_format import bool_to_ass, dim_color, seconds_to_ass_time
from utils.speaker_color import get_speaker_color_map
from utils.transcript_format import Turn, assign_speakers, group_words


def generate_subtitle(
    word_transcript_path: Path,
    output_path: Path,
    start: float,
    end: float,
    turns: Optional[List[Turn]] = None,
    base_style: ASSStyle = ASSStyle(),
    fade_in_ms: int = 50,
    fade_out_ms: int = 50,
    is_upper_case: bool = True,
):
    """
    Generates an .ass subtitle file for a specific time range using speaker-aware coloring.
    A few words are shown together, with the spoken one slightly brighter.
    """
    if not word_transcript_path.exists():
        raise FileNotFoundError(word_transcript_path)

    with open(word_transcript_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    clip_words = [w for w in data["words"] if w["start"] >= start and w["end"] <= end]

    if not clip_words:
        print(f"Warning: No words found for subtitle range {start}-{end}")
        return

    if turns:
        clip_words = assign_speakers(clip_words, turns)

    ranked_speakers, speaker_colors = get_speaker_color_map(clip_words)

    lines = []

    # -------- HEADER --------
    lines.append("[Script Info]")
    lines.append("ScriptType: v4.00+")
    lines.append("PlayResX: 1080")
    lines.append("PlayResY: 1920")
    lines.append("ScaledBorderAndShadow: yes")
    lines.append("")

    # -------- STYLES --------
    lines.append("[V4+ Styles]")
    lines.append(
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding"
    )

    # Generate dynamic styles based on ranked speakers
    for spk in ranked_speakers:
        color = speaker_colors[spk]

        lines.append(
            f"Style: {spk},{base_style.font_name},{base_style.font_size},"
            f"{dim_color(color, base_style.waiting_brightness)},&H000000FF,{base_style.outline_color},{base_style.back_color},"
            f"{bool_to_ass(base_style.bold)},{bool_to_ass(base_style.italic)},0,0,"
            f"100,100,0,0,1,{base_style.outline},{base_style.shadow},"
            f"{base_style.alignment},{base_style.margin_l},{base_style.margin_r},{base_style.margin_v},1"
        )

    lines.append("")

    # -------- EVENTS --------
    lines.append("[Events]")
    lines.append(
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
    )

    def display_text(word: dict) -> str:
        text = word["text"].strip()
        if not is_upper_case:
            return text
        if data.get("language") in ("tr", "az"):
            text = text.replace("i", "İ")
        return text.upper()

    for group in group_words(clip_words):
        speaker_id = group[0].get("speaker", "SPEAKER_00")
        texts = [display_text(w) for w in group]
        highlight = f"{{\\1c&H{speaker_colors[speaker_id][4:]}&}}"

        for i, word in enumerate(group):
            # The group stays on screen until its last word ends.
            is_last = i == len(group) - 1
            event_end = word["end"] if is_last else group[i + 1]["start"]
            fade_in, fade_out = fade_in_ms * (i == 0), fade_out_ms * is_last
            line = [*texts[:i], f"{highlight}{texts[i]}{{\\r}}", *texts[i + 1 :]]
            # The speaker id is also the style name, which sets the color.
            lines.append(
                f"Dialogue: 0,{seconds_to_ass_time(word['start'] - start)},"
                f"{seconds_to_ass_time(event_end - start)},{speaker_id},,"
                f"{base_style.margin_l},{base_style.margin_r},{base_style.margin_v},,"
                f"{{\\fad({fade_in},{fade_out})}}{' '.join(line)}"
            )

    output_path.write_text("\n".join(lines), encoding="utf-8")
