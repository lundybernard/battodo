"""The write that makes a new list with no task."""

from pathlib import Path
from typing import Any

from ..author import Author
from ..journal import Event
from ..list_header import ListHeader
from ..list_text import ListText
from ..lists import TodoSource, names_a_list
from ..parser import OPEN_HEADING
from ..projection import IMPORTED_EVENT, ListState
from ..refusal import RefusalError
from ..supplied import SuppliedListTitle
from .changeset import Changeset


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
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write the record, then the file of the list.

        Raises
        ------
        RefusalError
            As `lists` raises it, before the first write.
        """
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the new list, by its path.

        Raises
        ------
        RefusalError
            No list file can have the name, the journal has an unreadable
            line or does not hold the list files of the source yet, the
            journal or a file has the name already, or the title is
            refused.
        """
        self._refuse()
        state = ListState.from_snapshot(self._snapshot)
        return {self.path: ListText(state).text}

    def _refuse(self) -> None:
        """Refuse a bad name, a taken name, and a source that is not ready."""
        if not names_a_list(self._name):
            raise RefusalError(
                f'no list file can be named {self._name!r}', field='list_name'
            )
        # An unreadable line can hold the import of a list with this name.
        if self._source.journal.unreadable:
            raise RefusalError(
                f'the list {self._name!r} is not created; a create reads the '
                f'journal, and these lines of {self._source.journal.path} are '
                f'unreadable: {self._source.journal.unreadable}'
            )
        self._source.refuse_unimported()
        if self._name in self._source.states:
            raise RefusalError(
                f'the list {self._name!r} exists already', field='list_name'
            )
        try:
            # Finds a link with no target too.
            self.path.lstat()
        except FileNotFoundError:
            return
        raise RefusalError(
            f"'{self.path}' exists: btodo does not overwrite it",
            field='list_name',
        )

    @property
    def lists_read(self) -> dict[Path, str]:
        """The empty text, by the path: no file is there yet."""
        return {self.path: ''}

    @property
    def path(self) -> Path:
        """The file of the new list."""
        return self.source / f'{self._name}.md'

    @property
    def source(self) -> Path:
        """The source directory."""
        return self._source.path

    @property
    def events(self) -> list[Event]:
        """One `ListImported`, on a new stream."""
        stream = f'list/{self._source.draw_task_id()}'
        return [Event(IMPORTED_EVENT, stream, {'snapshot': self._snapshot})]

    @property
    def _snapshot(self) -> dict[str, Any]:
        """The full state of the new list."""
        return {
            'name': self._name,
            'header': ListHeader([OPEN_HEADING]).titled(self._title),
            'footer': [''],
            'children': [],
        }

    @property
    def _title(self) -> str:
        """The title given, or else the name, checked."""
        if self._raw_title is None:
            return SuppliedListTitle(self._name).checked
        return SuppliedListTitle(self._raw_title).checked
