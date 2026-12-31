from pathlib import Path

import pytest

from chapterize.settings import Settings, SettingsError


def test_defaults_need_no_environment():
    settings = Settings.from_env({})
    assert settings.gemini_models == ["gemini-helium", "gemini-4-hydrogen"]
    assert (settings.language, settings.light) == ("tr", False)


def test_home_can_be_moved():
    assert Settings.from_env({"CHAPTERIZE_HOME": "/srv/c"}).home == Path("/srv/c")


def test_empty_values_count_as_missing():
    assert Settings.from_env({"GEMINI_MODEL": "", "LIGHT": ""}) == Settings.from_env({})


def test_values_are_read():
    env = {"GEMINI_MODEL": "a, b", "LIGHT": "true", "YOUTUBE_COOKIES": "/c.txt"}
    settings = Settings.from_env(env)
    assert settings.gemini_models == ["a", "b"]
    assert settings.light and settings.youtube_cookies == Path("/c.txt")


def test_bad_number_names_the_setting():
    with pytest.raises(SettingsError, match="ENGAGEMENT_THRESHOLD"):
        Settings.from_env({"ENGAGEMENT_THRESHOLD": "yüksek"})


def test_missing_required_setting_is_named():
    with pytest.raises(SettingsError, match="GEMINI_API_KEY"):
        Settings.from_env({}).require("gemini_api_key")
