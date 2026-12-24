"""Compare the list files of a source with the lists that its journal gives."""

from functools import cached_property
from pathlib import Path

from .lists import TodoList, TodoSource
from .projection import ListState


class SourceReplay:
    """The lists of a journal beside the list files of its source."""

    def __init__(self, source: TodoSource) -> None:
        self._source = source

    @property
    def warnings(self) -> list[str]:
        """One line for each list file that btodo does not read."""
        raise NotImplementedError

    @property
    def _differences(self) -> list[str]:
        """The warning on each list whose file has another text."""
        raise NotImplementedError

    @property
    def _replays(self) -> list['ListReplay']:
        """Each list of the journal beside its file, by name."""
        raise NotImplementedError

    @property
    def _unknown(self) -> list[str]:
        """The warning on each list file that the journal does not know."""
        raise NotImplementedError

    @cached_property
    def _files(self) -> dict[str, TodoList | None]:
        """Each file that can be a list by its name, by that name."""
        raise NotImplementedError


class ListReplay:
    """One list of the journal beside its file."""

    def __init__(self, state: ListState, todo: TodoList | None) -> None:
        self._state = state
        self._todo = todo

    @property
    def difference(self) -> str | None:
        """Where the file first differs from the journal, or None."""
        raise NotImplementedError

    @property
    def _file_lines(self) -> list[str]:
        """The lines of the file."""
        raise NotImplementedError

    @property
    def _journal_lines(self) -> list[str]:
        """The lines that the journal gives."""
        raise NotImplementedError


def _quoted(line: str | None) -> str:
    """The line as a message shows it."""
    raise NotImplementedError


def _read(path: Path) -> TodoList | None:
    """The list file, or None where btodo cannot read it."""
    raise NotImplementedError
