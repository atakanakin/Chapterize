import base64
from pathlib import Path
from typing import List, Optional

from pydantic import BaseModel, Field

from core.config import GEMINI_VISION_MODELS
from model.streamer import StreamerBBox
from utils.llm_helper import ask_gemini

PROMPT = Path("prompt/streamer_detection_system.md")
QUESTION = "These frames are from one video. Locate the facecam window, if there is one."


class Facecam(BaseModel):
    box_2d: List[int] = Field(
        description="[ymin, xmin, ymax, xmax] normalized to 0-1000. "
        "Empty when there is no facecam window."
    )


def detect_streamer(frame_paths: List[Path]) -> Optional[StreamerBBox]:
    """Locates the facecam window in JPEG frames of a video. None if there is none."""
    if not frame_paths:
        raise ValueError("No frames provided for detection.")

    content = [
        {
            "type": "image",
            "mime_type": "image/jpeg",
            "data": base64.b64encode(path.read_bytes()).decode(),
        }
        for path in frame_paths
    ]
    content.append({"type": "text", "text": QUESTION})
    box = ask_gemini(GEMINI_VISION_MODELS, PROMPT, content, Facecam).box_2d

    if len(box) != 4:
        return None
    ymin, xmin, ymax, xmax = (value / 1000 for value in box)
    if not (0 <= xmin < xmax <= 1 and 0 <= ymin < ymax <= 1):
        return None
    return StreamerBBox(
        x=xmin, y=ymin, width=round(xmax - xmin, 3), height=round(ymax - ymin, 3)
    )
