"""The lock that a write command holds on its source directory."""

from pathlib import Path

from batconf import Configuration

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
        raise NotImplementedError

    def __enter__(self) -> None:
        """Take the lock, or wait until it is free.

        Raises
        ------
        TimeoutError
            Another process holds the lock for all of `WAIT`.
        OSError
            The directory cannot be read, or its file system has no lock.
        """
        raise NotImplementedError

    def __exit__(self, *_error: object) -> None:
        """Free the lock, also after an error in the block."""
        raise NotImplementedError

    def _wait_until(self, deadline: float, descriptor: int) -> None:
        """Try to take the lock until it is free, or until `deadline`."""
        raise NotImplementedError

    def _release(self) -> None:
        """Close the directory, which frees its lock."""
        raise NotImplementedError


def _take(descriptor: int) -> bool:
    """Take the lock on an open directory, and tell whether it was free."""
    raise NotImplementedError
