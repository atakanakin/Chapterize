import sys

import pytest

from chapterize.updater import update_yt_dlp


@pytest.fixture
def uv(tmp_path, monkeypatch):
    """A stand-in for uv that writes down its arguments."""

    def install(exit_code):
        script = tmp_path / "uv"
        script.write_text(f'#!/bin/sh\necho "$@" > "{tmp_path}/args"\nexit {exit_code}\n')
        script.chmod(0o755)
        monkeypatch.setenv("UV", str(script))
        return tmp_path / "args"

    return install


def test_yt_dlp_is_upgraded_in_the_running_environment(uv):
    args = uv(exit_code=0)
    assert update_yt_dlp()
    words = args.read_text().split()
    assert words[:2] == ["pip", "install"]
    # Others stay as they are, because upgrading them could break other packages.
    assert "--upgrade" not in words and "yt-dlp" in words
    assert words[words.index("--python") + 1] == sys.executable
    assert words[-1].startswith("yt-dlp[default,deno]")


def test_failed_update_is_not_an_error(uv, caplog):
    uv(exit_code=1)
    assert not update_yt_dlp()
    assert "yt-dlp" in caplog.text


def test_missing_uv_is_not_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("UV", str(tmp_path / "none"))
    assert not update_yt_dlp()
