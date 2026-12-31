"""The write of a whole file: the old file stays until the new one is done."""

from contextlib import suppress
from functools import cached_property
from os import fchmod, fchown, fstat, fsync, replace, stat_result
from os import open as os_open
from os.path import realpath
from pathlib import Path
from secrets import token_hex
from typing import TextIO

from ..append import open_unlinked
from ..refusal import RefusalError


class Replacement:
    """The new text of a whole file.

    A reader of the file finds the old text or the new text, never a part.
    `errors` is the error handler of the encoding. With `surrogateescape`, a
    byte that is not UTF-8 goes back as the caller read it.
    """

    def __init__(
        self, path: Path, text: str, *, errors: str = 'strict'
    ) -> None:
        self._path = path
        self._text = text
        self._errors = errors

    def write(self) -> None:
        """Write a temporary file beside the file, then rename it over it.

        An error leaves the file as it was, and no temporary file.

        Raises
        ------
        OSError
            The file cannot be replaced. The error names it.
        RefusalError
            The text cannot be encoded. The error names the file.
        """
        self.refuse_unencodable()
        try:
            self._complete(self._create())
        except OSError as error:
            raise OSError(
                error.errno, error.strerror, str(self._path)
            ) from error

    def refuse_unencodable(self) -> None:
        """Refuse a text that no file can hold.

        Raises
        ------
        RefusalError
            The text cannot be encoded. The error names the file.
        """
        try:
            self._text.encode(errors=self._errors)
        except UnicodeEncodeError as error:
            raise RefusalError(
                f"cannot write '{self._path}': {error}"
            ) from error

    def _create(self) -> TextIO:
        """Create the temporary file, and open it.

        One that replaces a file starts private, because its mode and its
        group are set after the create.
        """
        return open(
            self._temporary,
            'x',
            encoding='utf-8',
            errors=self._errors,
            opener=_open_private if self._old_status else None,
        )

    def _complete(self, handle: TextIO) -> None:
        """Fill the temporary file and rename it, or remove it."""
        try:
            with handle:
                self._fill(handle)
            replace(self._temporary, self._target)
        finally:
            # The rename leaves nothing to remove. An error here must not
            # hide the first one.
            with suppress(OSError):
                self._temporary.unlink()

    def _fill(self, handle: TextIO) -> None:
        """Write the text to the temporary file, and sync it to the disk.

        The temporary file takes the group and the permission bits of the
        file that it replaces. For a new file, it keeps those of a plain
        create.
        """
        if self._old_status:
            # The group goes first, so the mode opens the file to no other.
            fchown(handle.fileno(), -1, self._old_status.st_gid)
            fchmod(handle.fileno(), self._old_status.st_mode & 0o777)
        handle.write(self._text)
        handle.flush()
        fsync(handle.fileno())

    @cached_property
    def _temporary(self) -> Path:
        """A new hidden name beside the target.

        Its suffix is not `.md`, because every `*.md` file can be a list. It
        holds only the start of the target name, to stay within the length
        limit of a name. Cached: `token_hex` draws a new value on each call.
        """
        return self._target.with_name(
            f'.{self._target.name[:32]}.{token_hex(4)}.tmp'
        )

    @cached_property
    def _target(self) -> Path:
        """The file, in its resolved directory.

        A link at `path` stays unresolved, so that `_old_status` refuses it.
        Cached: the temporary file must stand in the directory of the file.
        """
        return Path(realpath(self._path.parent), self._path.name)

    @cached_property
    def _old_status(self) -> stat_result | None:
        """The status of the file to replace, or None where there is none.

        The open refuses a symbolic link, and a file that the process cannot
        write, because a rename checks neither. Cached: one read gives group
        and mode.
        """
        try:
            with open(self._target, 'r+b', opener=open_unlinked) as handle:
                return fstat(handle.fileno())
        except FileNotFoundError:
            return None


def _open_private(path: str, flags: int) -> int:
    """Open `path` with access for its owner alone, as an `opener` does."""
    return os_open(path, flags, 0o600)
