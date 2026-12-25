"""The lock that a write command holds on its source directory."""

from fcntl import LOCK_EX, LOCK_NB, flock
from os import O_RDONLY, close
from os import open as os_open
from pathlib import Path
from time import monotonic, sleep

from batconf import Configuration

from .lists import TodoSource
from .refusal import RefusalError

# How long a command waits for the lock, in seconds.
WAIT = 5.0
# How long it waits between two tries, in seconds.
PAUSE = 0.05


class SourceLock:
    """The lock on a source directory, for the length of one `with` block.

    The lock is on the directory itself, so a sync tool finds no lock file
    to carry. It is advisory: it stops only a program that takes it too. A
    directory that is not there holds no list to write, and takes no lock.
    """

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._descriptor: int | None = None

    @classmethod
    def from_config(cls, conf: Configuration) -> 'SourceLock':
        """Build the lock of the source that a resolved configuration names."""
        return cls(TodoSource.from_config(conf).path)

    def __enter__(self) -> None:
        """Take the lock, or wait until it is free.

        Raises
        ------
        LockedError
            Another process holds the lock for all of `WAIT`.
        OSError
            The directory cannot be read, or its file system has no lock.
        """
        if not self._directory.is_dir():
            return
        self._descriptor = os_open(self._directory, O_RDONLY)
        try:
            self._wait_until(monotonic() + WAIT, self._descriptor)
        except BaseException:
            # `__exit__` does not run after an error here.
            self._release()
            raise

    def __exit__(self, *_error: object) -> None:
        """Free the lock, also after an error in the block."""
        self._release()

    def _wait_until(self, deadline: float, descriptor: int) -> None:
        """Try to take the lock until it is free, or until `deadline`."""
        while not _take(descriptor):
            if monotonic() >= deadline:
                raise LockedError(
                    f"'{self._directory}' is in use by another btodo: "
                    'run the command again'
                )
            sleep(PAUSE)

    def _release(self) -> None:
        """Close the directory, which frees its lock."""
        if self._descriptor is not None:
            close(self._descriptor)
            self._descriptor = None


def _take(descriptor: int) -> bool:
    """Take the lock on an open directory, and tell whether it was free."""
    try:
        flock(descriptor, LOCK_EX | LOCK_NB)
    except BlockingIOError:
        return False
    return True


class LockedError(RefusalError):
    """Another process holds the lock of the source."""
