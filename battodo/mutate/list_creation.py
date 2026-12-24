"""The write that makes a new list with no task."""

from pathlib import Path

from ..journal import Event
from ..lists import TodoSource


class ListCreation:
    """The creation of a list: the import record of a list with no task.

    The journal then gives the list, and btodo generates its file. Without
    a title, the list takes its name as the title.
    """

    def __init__(
        self, source: TodoSource, name: str, title: str | None = None
    ) -> None:
        self._source = source
        self._name = name
        self._raw_title = title

    def write(self) -> None:
        """Write the record, then the file of the list.

        Raises
        ------
        ValueError
            As `lists` raises it, before the first write.
        """
        raise NotImplementedError

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the new list, by its path.

        Raises
        ------
        ValueError
            No list file can have the name, the journal does not hold the
            list files of the source yet, the journal or a file has the
            name already, or the title is refused.
        """
        raise NotImplementedError

    @property
    def lists_read(self) -> dict[Path, str]:
        """The empty text, by the path: no file is there yet."""
        raise NotImplementedError

    @property
    def path(self) -> Path:
        """The file of the new list."""
        raise NotImplementedError

    @property
    def source(self) -> Path:
        """The source directory."""
        raise NotImplementedError

    @property
    def events(self) -> list[Event]:
        """One `ListImported`, on a new stream."""
        raise NotImplementedError
