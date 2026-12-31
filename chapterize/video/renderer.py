import subprocess
from pathlib import Path
from typing import Optional, Tuple

from chapterize.media import probe
from chapterize.models import Box, Clip
from chapterize.video.encoder import get_encoder

WIDTH, HEIGHT = 1080, 1920
FACECAM_HEIGHT = HEIGHT * 6 // 16  # Top part of the split screen
FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

Area = Tuple[float, float, float, float]  # x, y, width, height in pixels


def _crop_to_fill(area: Area, width: int, height: int) -> str:
    """Filter that fills width x height with the center of area, without stretching."""
    x, y, w, h = area
    crop_w, crop_h = min(w, h * width / height), min(h, w * height / width)
    crop_x, crop_y = x + (w - crop_w) / 2, y + (h - crop_h) / 2
    crop = f"crop={int(crop_w)}:{int(crop_h)}:{int(crop_x)}:{int(crop_y)}"
    return f"{crop},scale={width}:{height},setsar=1"


def _filter_path(path: Path) -> str:
    """Escapes a path once for the filter option and once for the filter graph."""
    option = str(path).replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
    return "'" + option.replace("'", "'\\''") + "'"


class Renderer:
    """Cuts vertical shorts out of one video."""

    def __init__(self, video: Path, facecam: Optional[Box] = None, light: bool = False):
        """light: spend less CPU on encoding. The size stays the same."""
        self._video = video
        self._light = light
        self._layout = self._build_layout(facecam)

    def _build_layout(self, facecam: Optional[Box]) -> str:
        """Split screen (facecam top, content bottom), or a center crop without one."""
        source_w, source_h, _ = probe(self._video)
        frame = (0, 0, source_w, source_h)
        if facecam is None:
            return f"[0:v]{_crop_to_fill(frame, WIDTH, HEIGHT)}"

        streamer = (
            facecam.x * source_w,
            facecam.y * source_h,
            facecam.width * source_w,
            facecam.height * source_h,
        )
        return (
            f"[0:v]{_crop_to_fill(streamer, WIDTH, FACECAM_HEIGHT)}[top];"
            f"[0:v]{_crop_to_fill(frame, WIDTH, HEIGHT - FACECAM_HEIGHT)}[bottom];"
            "[top][bottom]vstack=inputs=2"
        )

    def render(
        self, audio: Path, clip: Clip, output: Path, subtitles: Optional[Path] = None
    ) -> None:
        """Cuts, crops and subtitles a short in a single encode."""
        filters = self._layout
        if subtitles:
            fonts = _filter_path(FONTS_DIR)
            filters += f",ass={_filter_path(subtitles)}:fontsdir={fonts}"

        cut = ["-ss", str(clip.start), "-t", str(clip.end - clip.start)]
        ffmpeg, encoder = get_encoder(self._light)
        cmd = [ffmpeg, "-v", "error", "-nostdin", "-y"]
        cmd += [*cut, "-i", str(self._video), *cut, "-i", str(audio)]
        cmd += ["-filter_complex", f"{filters},format=yuv420p[v]"]
        cmd += ["-map", "[v]", "-map", "1:a:0", *encoder, "-profile:v", "high"]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        subprocess.run([*cmd, str(output)], check=True)
