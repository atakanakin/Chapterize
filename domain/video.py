import subprocess
from functools import cached_property
from pathlib import Path
from typing import Optional, Tuple, Union

from model.streamer import StreamerBBox
from service.detect_streamer import detect_streamer
from utils.extract_frames import extract_frames
from utils.media import probe
from utils.video_encoder import get_encoder

SHORT_SIZE = (1080, 1920)
LIGHT_SHORT_SIZE = (720, 1280)
STREAMER_SHARE = 6 / 16  # Top part of the split screen
FONTS_DIR = "assets/fonts"

Box = Tuple[float, float, float, float]  # x, y, width, height in pixels


def _crop_to_fill(box: Box, width: int, height: int) -> str:
    """Filter that fills width x height with the center of box, without stretching."""
    x, y, w, h = box
    crop_w, crop_h = min(w, h * width / height), min(h, w * height / width)
    crop_x, crop_y = x + (w - crop_w) / 2, y + (h - crop_h) / 2
    crop = f"crop={int(crop_w)}:{int(crop_h)}:{int(crop_x)}:{int(crop_y)}"
    return f"{crop},scale={width}:{height},setsar=1"


class Video:
    def __init__(
        self,
        path: Union[str, Path],
        streamer_bbox: Optional[StreamerBBox] = None,
        light: bool = False,
    ):
        """light: render smaller and faster, for machines with little CPU."""
        self.path = Path(path)
        self.light = light
        self.streamer_bbox = streamer_bbox

    @cached_property
    def resolution(self) -> Tuple[int, int]:
        """Returns (width, height)."""
        return probe(self.path)[:2]

    def find_streamer(self) -> None:
        """Detects the streamer's bounding box, if any, using the Gemini model."""
        frames = extract_frames(video_path=self.path, frame_count=2)
        streamer_detection = detect_streamer(frames)
        print(f"Streamer Detection: {streamer_detection}")
        self.streamer_bbox = streamer_detection.bounding_box

    def _layout(self) -> str:
        """Split screen (streamer top, content bottom), or a center crop without one."""
        width, height = LIGHT_SHORT_SIZE if self.light else SHORT_SIZE
        streamer_height = int(height * STREAMER_SHARE)
        source_w, source_h = self.resolution
        frame = (0, 0, source_w, source_h)
        bbox = self.streamer_bbox
        if bbox is None:
            return f"[0:v]{_crop_to_fill(frame, width, height)}"

        streamer = (
            bbox.x * source_w,
            bbox.y * source_h,
            bbox.width * source_w,
            bbox.height * source_h,
        )
        return (
            f"[0:v]{_crop_to_fill(streamer, width, streamer_height)}[top];"
            f"[0:v]{_crop_to_fill(frame, width, height - streamer_height)}[bottom];"
            "[top][bottom]vstack=inputs=2"
        )

    def render_short(
        self,
        audio_path: Union[str, Path],
        start_time: float,
        end_time: float,
        output_path: Union[str, Path],
        subtitle_path: Optional[Path] = None,
    ) -> Path:
        """
        Cuts, crops and subtitles a vertical short in a single encode.

        A subtitle file that does not exist is skipped: clips without speech have none.
        """
        output_path = Path(output_path)
        filters = self._layout()
        if subtitle_path and subtitle_path.exists():
            filters += f",ass='{subtitle_path}':fontsdir='{FONTS_DIR}'"

        clip = ["-ss", str(start_time), "-t", str(end_time - start_time)]
        ffmpeg, encoder = get_encoder(self.light)
        cmd = [ffmpeg, "-v", "error", "-y"]
        cmd += [*clip, "-i", str(self.path), *clip, "-i", str(audio_path)]
        cmd += ["-filter_complex", f"{filters},format=yuv420p[v]"]
        cmd += ["-map", "[v]", "-map", "1:a:0", *encoder, "-profile:v", "high"]
        cmd += ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        subprocess.run([*cmd, str(output_path)], check=True)
        return output_path
