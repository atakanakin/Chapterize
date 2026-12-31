import fcntl
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class AlreadyRunning(Exception):
    """Another run holds the lock."""


@contextmanager
def single_run(path: Path, wait: float = 0) -> Iterator[None]:
    """
    Allows one run at a time. The system frees the lock even if a run is killed.

    wait: seconds to wait for another run to end.
    """
    deadline = time.monotonic() + wait
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as file:
        while True:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise AlreadyRunning("Another run is still working") from None
                time.sleep(0.2)
        yield
