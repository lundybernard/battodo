"""The write that changes the title or the parked mark of a list."""

from dataclasses import replace
from pathlib import Path
from typing import Any

from ..author import Author
from ..journal import Event
from ..list_header import PARKED_COMMENT, PARKED_MARKER
from ..list_text import ListText
from ..lists import TodoList, TodoSource
from ..projection import IMPORTED_EVENT, LIST_UPDATED_EVENT, ListState
from ..refusal import RefusalError
from ..supplied import SuppliedListTitle
from .changeset import Changeset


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
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write the record, then the file of the list.

        Raises
        ------
        RefusalError, ListError
            As `lists` raises them, before the first write.
        """
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The new text of the list, by its path.

        Raises
        ------
        RefusalError
            The journal does not hold the list files of the source yet, the
            update changes nothing, the title is refused, or the parked mark
            stands where btodo does not take it out.
        ListError
            No list has the name.
        """
        self._source.refuse_unimported()
        text = self._text
        if self._parked is False:
            self._refuse_mark(text)
        return {self.path: text}

    def _refuse_mark(self, text: str) -> None:
        """Refuse a text that still parks the list."""
        for line in text.split('\n'):
            if PARKED_MARKER in line:
                raise RefusalError(
                    f'{self._name!r} stays parked: btodo takes out only '
                    f'{PARKED_COMMENT!r}, and the line {line!r} holds the '
                    'mark too',
                    field='parked',
                )

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source gives it, by its path."""
        return {self.path: self._todo.text}

    @property
    def path(self) -> Path:
        """The file of the list."""
        return self._todo.path

    @property
    def source(self) -> Path:
        """The source directory."""
        return self._source.path

    @property
    def events(self) -> list[Event]:
        """One `ListUpdated`, on the stream of the list.

        It holds the old and the new value of each change.
        """
        payload = {'snapshot': {'name': self._name}, 'delta': self._delta}
        return [Event(LIST_UPDATED_EVENT, self._stream, payload)]

    @property
    def _text(self) -> str:
        """The list with the changes, as the replay of the record gives it."""
        # A copy: the source keeps the state that it read.
        state = replace(self._state)
        state.edit(self._delta)
        return ListText(state).text

    @property
    def _edited(self) -> ListState:
        """The state with the changes, as the replay of the record gives it."""
        raise NotImplementedError

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """The old and the new value of each change."""
        delta = {
            name: [old, new]
            for name, old, new in (
                ('title', self._state.title, self._title),
                ('parked', self._todo.parked, self._parked),
            )
                if new not in (None, old)
        }  # fmt: skip
        if not delta:
            raise RefusalError(f'nothing to update: {self._no_change}')
        return delta

    @property
    def _no_change(self) -> str:
        """Why the update changes nothing."""
        if self._title is None and self._parked is None:
            return 'name a title or a parked mark'
        return 'the list already holds each given value'

    @property
    def _title(self) -> str | None:
        """The title given, checked, or None without one."""
        if self._raw_title is None:
            return None
        return SuppliedListTitle(self._raw_title).checked

    @property
    def _state(self) -> ListState:
        """The list, as the journal gives it."""
        return self._source.states[self._todo.name]

    @property
    def _todo(self) -> TodoList:
        """The list that has the name."""
        return self._source.named(self._name)

    @property
    def _stream(self) -> str:
        """The stream of the latest import of the list."""
        return next(
            event['stream_id']
            for event in reversed(self._source.journal.events)
                if event.get('type') == IMPORTED_EVENT
                and event['payload']['snapshot']['name'] == self._name
        )  # fmt: skip
