import fcntl
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class AlreadyRunning(Exception):
    """Another run holds the lock."""


@contextmanager
def single_run(path: Path) -> Iterator[None]:
    """Allows one run at a time. The system frees the lock even if a run is killed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AlreadyRunning("Another run is still working") from None
        yield
