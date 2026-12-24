"""Kernel managed locks for cooperating processes on the same filesystem."""

import fcntl
import time
from pathlib import Path
from typing import TextIO


def acquire_file_lock(path: Path, *, timeout: float) -> TextIO:
    """Acquire a persistent lock file without removing its inode."""
    handle = path.open("a")
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return handle
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for lock: {path}") from None
                time.sleep(min(0.05, remaining))
    except BaseException:
        handle.close()
        raise
