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


def test_run_can_wait_for_a_short_one_to_end(tmp_path):
    path = tmp_path / "lock"
    code = (
        "import pathlib, sys, time\n"
        "from chapterize.lock import single_run\n"
        "with single_run(pathlib.Path(sys.argv[1])):\n"
        "    print('locked', flush=True)\n"
        "    time.sleep(0.5)\n"
    )
    cmd = [sys.executable, "-c", code, path]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as other:
        other.stdout.readline()
        with single_run(path, wait=10):
            pass
