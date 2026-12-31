"""All settings, read from the environment or the .env file next to the package."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Mapping, Optional
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from chapterize.publishing.schedule import Window, parse_windows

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


def _windows(env: Mapping[str, str]) -> List[Window]:
    try:
        windows = parse_windows(env.get("POST_WINDOWS") or "12:00-15:00,18:00-22:00")
    except ValueError as error:
        raise SettingsError(f"POST_WINDOWS: {error}") from None
    per_day = _number(env, "POSTS_PER_DAY", str(len(windows)))
    if per_day != len(windows):
        raise SettingsError(
            f"POSTS_PER_DAY is {per_day:g}, but POST_WINDOWS has {len(windows)} ranges. "
            "Each post of the day needs its own range"
        )
    return windows


def _timezone(env: Mapping[str, str]) -> ZoneInfo:
    name = env.get("TIMEZONE") or "Europe/Istanbul"
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):
        raise SettingsError(f"TIMEZONE '{name}' is unknown") from None


@dataclass(frozen=True)
class Settings:
    gemini_api_key: Optional[str]
    gemini_models: List[str]
    gemini_vision_models: List[str]
    engagement_threshold: float
    language: str
    light: bool
    youtube_cookies: Optional[Path]
    buffer_api_key: Optional[str]
    post_windows: List[Window]  # One post goes out in each, every day
    timezone: ZoneInfo
    youtube_category_id: str
    telegram_bot_token: Optional[str]
    telegram_chat_id: Optional[str]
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
            buffer_api_key=env.get("BUFFER_API_KEY") or None,
            post_windows=_windows(env),
            timezone=_timezone(env),
            youtube_category_id=env.get("YOUTUBE_CATEGORY_ID") or "24",
            telegram_bot_token=env.get("TELEGRAM_BOT_TOKEN") or None,
            telegram_chat_id=env.get("TELEGRAM_CHAT_ID") or None,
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
