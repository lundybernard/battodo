"""An append to a file of a source: the file takes all of it, or none."""

from collections.abc import Iterator
from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from io import FileIO
from os import fstat
from pathlib import Path


@contextmanager
def append_to(path: Path) -> Iterator[FileIO]:
    """Open the file at `path` to append, and lock it until the block ends.

    An error in the block cuts the file back to its old size, or removes
    a file that was not there. The handle has no buffer, so the close of
    the file has nothing left to write.
    """
    existed = path.exists()
    with path.open('ab', buffering=0) as handle:
        flock(handle.fileno(), LOCK_EX)
        size = fstat(handle.fileno()).st_size
        try:
            yield handle
        except BaseException:
            handle.truncate(size)
            if not existed:
                path.unlink()
            raise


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
