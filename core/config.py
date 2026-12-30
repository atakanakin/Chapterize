import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()

BASE_DATA_DIR = Path("data")
AUDIO_DIR = "audio"
TRANSCRIPT_DIR = "transcript"
CHAPTER_DIR = "chapter"
VIDEO_DIR = "video"
FRAME_DIR = "frame"
SUBTITLE_DIR = "subtitle"
SHORT_DIR = "short"
FINAL_DIR = "final"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")


def _models(name: str, default: str) -> list[str]:
    """Comma-separated model ids. The next one is used when one is unavailable."""
    return [m.strip() for m in (os.getenv(name) or default).split(",") if m.strip()]


# Free quotas are counted per model, and Flash-Lite has a much larger one.
GEMINI_MODELS = _models("GEMINI_MODEL", "gemini-helium,gemini-4-hydrogen")
GEMINI_VISION_MODELS = _models(
    "GEMINI_VISION_MODEL", "gemini-3.5-flash-lite,gemini-helium"
)

ENGAGEMENT_THRESHOLD = float(os.getenv("ENGAGEMENT_THRESHOLD", "0.65"))
