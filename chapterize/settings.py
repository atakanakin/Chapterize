"""All settings, read from the environment or the .env file next to the package."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Mapping, Optional

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent


class SettingsError(Exception):
    """A setting is missing or invalid. The message says which one."""


def _list(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _number(env: Mapping[str, str], name: str, default: str) -> float:
    try:
        return float(env.get(name) or default)
    except ValueError:
        raise SettingsError(f"{name} must be a number, not '{env[name]}'") from None


@dataclass(frozen=True)
class Settings:
    gemini_api_key: Optional[str]
    gemini_models: List[str]
    gemini_vision_models: List[str]
    engagement_threshold: float
    language: str
    light: bool
    youtube_cookies: Optional[Path]
    home: Path  # Queue and shorts that wait to be published

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(PROJECT_DIR / ".env")
        return cls.from_env(os.environ)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        cookies = env.get("YOUTUBE_COOKIES")
        return cls(
            gemini_api_key=env.get("GEMINI_API_KEY") or None,
            # Free quotas are counted per model, and Flash-Lite has a much larger one.
            gemini_models=_list(
                env.get("GEMINI_MODEL") or "gemini-helium,gemini-4-hydrogen"
            ),
            gemini_vision_models=_list(
                env.get("GEMINI_VISION_MODEL") or "gemini-3.5-flash-lite,gemini-helium"
            ),
            engagement_threshold=_number(env, "ENGAGEMENT_THRESHOLD", "0.65"),
            language=env.get("VIDEO_LANGUAGE") or "tr",
            light=(env.get("LIGHT") or "").lower() in ("1", "true", "yes"),
            youtube_cookies=Path(cookies).expanduser() if cookies else None,
            home=Path(
                env.get("CHAPTERIZE_HOME") or "~/.local/share/chapterize"
            ).expanduser(),
        )

    def require(self, field: str) -> str:
        """Returns a setting that is optional in general but needed here."""
        value = getattr(self, field)
        if not value:
            raise SettingsError(f"{field.upper()} is not set in .env")
        return value
