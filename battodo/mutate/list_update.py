"""The write that changes the title or the parked mark of a list."""

from pathlib import Path

from ..journal import Event
from ..lists import TodoSource


class ListUpdate:
    """The update of a list: its title, its parked mark, or both.

    None leaves the value as it is. The replay makes the same change to the
    header of the list, and each task stays as it is.
    """

    def __init__(
        self,
        source: TodoSource,
        name: str,
        title: str | None = None,
        parked: bool | None = None,
    ) -> None:
        self._source = source
        self._name = name
        self._raw_title = title
        self._parked = parked

    def write(self) -> None:
        """Write the record, then the file of the list.

        Raises
        ------
        ValueError, ListError
            As `lists` raises them, before the first write.
        """
        raise NotImplementedError

    @property
    def lists(self) -> dict[Path, str]:
        """The new text of the list, by its path.

        Raises
        ------
        ValueError
            The journal does not hold the list files of the source yet, the
            update changes nothing, the title is refused, or the parked mark
            stands where btodo does not take it out.
        ListError
            No list has the name.
        """
        raise NotImplementedError

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source gives it, by its path."""
        raise NotImplementedError

    @property
    def path(self) -> Path:
        """The file of the list."""
        raise NotImplementedError

    @property
    def source(self) -> Path:
        """The source directory."""
        raise NotImplementedError

    @property
    def events(self) -> list[Event]:
        """One `ListUpdated`, on the stream of the list.

        It holds the old and the new value of each change.
        """
        raise NotImplementedError
