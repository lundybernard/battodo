"""The read of a file that a person or another program can write."""

from pathlib import Path

from .refusal import RefusalError


def read_utf8(path: Path) -> str:
    """The text of the file at `path`.

    Raises
    ------
    RefusalError
        The file is not UTF-8.
    OSError
        The file cannot be read.
    """
    try:
        return path.read_text(encoding='utf-8')
    except UnicodeDecodeError as error:
        raise RefusalError(str(error)) from error
