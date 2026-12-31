import importlib
import logging
import os
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

REQUIREMENT = "yt-dlp[default,deno]"
# Only these change, because upgrading shared packages could break other ones.
PACKAGES = ("yt-dlp", "yt-dlp-ejs", "deno")
UV_FOLDERS = ("~/.local/bin", "~/.cargo/bin", "/opt/homebrew/bin", "/usr/local/bin")


def _find_uv() -> Optional[str]:
    """Cron runs with a minimal PATH, so the usual folders are searched too."""
    if uv := os.environ.get("UV"):
        return uv
    folders = [str(Path(folder).expanduser()) for folder in UV_FOLDERS]
    return shutil.which("uv") or shutil.which("uv", path=os.pathsep.join(folders))


def update_yt_dlp() -> bool:
    """
    Installs the newest yt-dlp, because YouTube changes break old versions.

    Has to run before yt_dlp is imported. If it fails, the old version is kept.
    """
    uv = _find_uv()
    if uv is None:
        log.warning("Could not update yt-dlp: uv was not found")
        return False
    before = version("yt-dlp")
    # Pre-releases of yt-dlp get fixes for YouTube first.
    cmd = [uv, "pip", "install", "--quiet", "--prerelease=allow"]
    cmd += ["--python", sys.executable]
    for package in PACKAGES:
        cmd += ["--upgrade-package", package]
    try:
        subprocess.run([*cmd, REQUIREMENT], check=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("Could not update yt-dlp, going on with %s: %s", before, error)
        return False
    importlib.invalidate_caches()
    log.info("yt-dlp: %s -> %s", before, version("yt-dlp"))
    return True
