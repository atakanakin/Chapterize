import subprocess
import sys

import pytest

from chapterize.lock import AlreadyRunning, single_run


def test_second_run_is_refused_until_the_first_ends(tmp_path):
    path = tmp_path / "home" / "lock"
    with single_run(path):
        with pytest.raises(AlreadyRunning):
            with single_run(path):
                pass
    with single_run(path):
        pass


def test_killed_run_leaves_no_lock(tmp_path):
    path = tmp_path / "lock"
    code = (
        "import os, pathlib, sys\n"
        "from chapterize.lock import single_run\n"
        "with single_run(pathlib.Path(sys.argv[1])):\n"
        "    os.kill(os.getpid(), 9)\n"
    )
    assert subprocess.run([sys.executable, "-c", code, path]).returncode == -9
    with single_run(path):
        pass
