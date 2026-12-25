"""An append to a file of a source: the file takes all of it, or none."""

from collections.abc import Iterator
from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from io import FileIO
from os import O_NOFOLLOW, fstat, fsync
from os import open as os_open
from pathlib import Path


@contextmanager
def append_to(path: Path) -> Iterator[FileIO]:
    """Open the file at `path` to append, and lock it until the block ends.

    An error in the block cuts the file back to its old size. A new file
    then stays, and it is empty. The handle has no buffer, so the close of
    the file has nothing left to write.

    Raises
    ------
    OSError
        The file is a symbolic link, or it cannot be opened, locked, or cut
        back. The error of an open or of a cut names the file.
    """
    with open(path, 'ab', buffering=0, opener=open_unlinked) as handle:
        flock(handle.fileno(), LOCK_EX)
        size = fstat(handle.fileno()).st_size
        try:
            yield handle
        except BaseException:
            _cut(handle, size)
            raise


def open_unlinked(path: str, flags: int) -> int:
    """Open `path`, and follow no symbolic link there, as an `opener` does."""
    return os_open(path, flags | O_NOFOLLOW, 0o666)


def _cut(handle: FileIO, size: int) -> None:
    """Cut the file back to `size`, and sync the cut to the disk."""
    try:
        handle.truncate(size)
        fsync(handle.fileno())
    except OSError as error:
        raise OSError(
            error.errno,
            f'{error.strerror}; the file can keep the failed write',
            str(handle.name),
        ) from error


def write_all(handle: FileIO, text: str) -> None:
    """Write the text to `handle`, which can take a part of it at a time.

    Raises
    ------
    OSError
        The file does not take the text. The error names the file.
    """
    data = text.encode()
    try:
        while data:
            data = data[handle.write(data) :]
    except OSError as error:
        raise OSError(error.errno, error.strerror, str(handle.name)) from error
