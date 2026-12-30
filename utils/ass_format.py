def seconds_to_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def bool_to_ass(value: bool) -> int:
    return -1 if value else 0


def dim_color(color: str, brightness: float) -> str:
    """Darkens an &HAABBGGRR color and keeps its transparency."""
    channels = [int(color[i : i + 2], 16) for i in (4, 6, 8)]
    return color[:4] + "".join(f"{round(c * brightness):02X}" for c in channels)
