"""Lay the history of one task out as indented text, or as JSON."""

from json import dumps
from typing import Any

from ..history import HistoryEntry, TaskHistory
from ..shown_text import shown_lines

# The text form of a history indents each level by two spaces.
_INDENT = '  '


class HistoryView:
    """A history rendered for a terminal: a header, then the entries."""

    def __init__(self, history: TaskHistory) -> None:
        self._history = history

    @property
    def text(self) -> str:
        """The header, then each entry. Without a trailing newline."""
        return shown_lines([self._header, *self._entry_lines])

    @property
    def _header(self) -> str:
        """The title of the task and its `[ID:]`, or the `[ID:]` alone."""
        if not self._history.title:
            return self._marker
        return f'{self._history.title} {self._marker}'

    @property
    def _entry_lines(self) -> list[str]:
        """The lines of each entry, in the order of the entries."""
        return [
            line
            for entry in self._entries
            for line in entry.lines
        ]  # fmt: skip

    @property
    def _marker(self) -> str:
        """The `[ID:]` of the task."""
        return f'[ID:{self._history.task_id}]'

    @property
    def _entries(self) -> list['_HistoryEntryView']:
        """The entries of the history, each laid out as text."""
        return [_HistoryEntryView(entry) for entry in self._history.entries]


class _HistoryEntryView:
    """One entry of a history: its day and kind, then its attributes."""

    def __init__(self, entry: HistoryEntry) -> None:
        self._entry = entry

    @property
    def lines(self) -> list[str]:
        """The day and the kind, then one `key=value` line each."""
        return [
            f'{_INDENT}{self._day}{_INDENT}{self._entry.kind}',
            *(
                f'{_INDENT * 2}{key}={value}'
                for key, value in self._entry.attrs.items()
            ),
        ]

    @property
    def _day(self) -> str:
        """The day of the entry, as an ISO date."""
        return self._entry.day.isoformat()


class HistoryJsonView:
    """A history laid out as JSON, for an agent to read."""

    def __init__(self, history: TaskHistory) -> None:
        self._history = history

    @property
    def json(self) -> str:
        """`_data` as a JSON document, indented for a person to read too.

        The schema is a contract for agents; see `_data` for its shape.
        """
        return dumps(self._data, indent=2)

    @property
    def _data(self) -> dict[str, Any]:
        """The machine-readable form of the history.

        Shaped as::

            {"id": "ab12cd", "title": "Renew the parking permit",
             "entries": [{"kind": "TaskCompleted", "day": "2026-09-30",
                          "attrs": {"cost": "45.00"}}]}

        `title` is null when no event of the task's own records one.
        """
        return {
            'id': self._history.task_id,
            'title': self._history.title,
            'entries': [entry.data for entry in self._entries],
        }

    @property
    def _entries(self) -> list['_HistoryEntryJsonView']:
        """The entries of the history, each laid out as JSON."""
        return [
            _HistoryEntryJsonView(entry) for entry in self._history.entries
        ]


class _HistoryEntryJsonView:
    """One entry of a history laid out as JSON."""

    def __init__(self, entry: HistoryEntry) -> None:
        self._entry = entry

    @property
    def data(self) -> dict[str, Any]:
        """The entry as `HistoryJsonView._data` records it."""
        return {
            'kind': self._entry.kind,
            'day': self._entry.day.isoformat(),
            'attrs': self._entry.attrs,
        }
