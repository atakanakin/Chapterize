import base64
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

from chapterize.ai.gemini import GeminiClient
from chapterize.media import grab_frames
from chapterize.models import Box

FRAMES = 3
QUESTION = "These frames are from one video. Locate the facecam window, if there is one."


class Facecam(BaseModel):
    box_2d: List[int] = Field(
        description="[ymin, xmin, ymax, xmax] normalized to 0-1000. "
        "Empty when there is no facecam window."
    )


def _to_box(box_2d: List[int]) -> Optional[Box]:
    if len(box_2d) != 4:
        return None
    ymin, xmin, ymax, xmax = (value / 1000 for value in box_2d)
    if not (0 <= xmin < xmax <= 1 and 0 <= ymin < ymax <= 1):
        return None
    return Box(xmin, ymin, round(xmax - xmin, 3), round(ymax - ymin, 3))


class FacecamFinder:
    """Locates the facecam window of a gaming or reaction video."""

    def __init__(self, gemini: GeminiClient, models: List[str]):
        self._gemini = gemini
        self._models = models

    def find(self, video: Path) -> Optional[Box]:
        content = [
            {
                "type": "image",
                "mime_type": "image/jpeg",
                "data": base64.b64encode(frame).decode(),
            }
            for frame in grab_frames(video, FRAMES)
        ]
        content.append({"type": "text", "text": QUESTION})
        reply = self._gemini.ask(self._models, "facecam_finder", content, Facecam)
        return _to_box(reply.box_2d)
