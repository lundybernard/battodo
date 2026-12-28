"""The `HistoryPage` of one task: a block for each event of the journal.

This module imports no Textual. Each text of a page is ready for a screen, as
in `models.py`.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from ..journal import (
    ADDED_EVENT,
    ANNOTATED_EVENT,
    COMPLETED_EVENT,
    SCRATCHED_EVENT,
    UPDATED_EVENT,
)
from .history_event import HistoryEvent
from .labels import HEADINGS, HEADLINES, LABELS
from .models import messages, short_banner_text
from .session import Answer, History
from .task_page import Entry
from .text import many_lines, one_line, shortened

# What starts each line that goes on with a stored text: a later line of the
# text, or the rest of a line that is wider than the screen.
INDENT = '  '
# The row of `HEADLINES` for each type of an event.
_KINDS = {
    ADDED_EVENT: 'added',
    ANNOTATED_EVENT: 'note',
    COMPLETED_EVENT: 'completed',
    SCRATCHED_EVENT: 'scratched',
    UPDATED_EVENT: 'changed',
}
# The row of `LABELS` for each name of a record.
_FIELDS = {
    'ID': 'task_id',
    'P': 'priority',
    'LOE': 'loe',
    'DUE': 'due',
    'REPEAT': 'repeat',
    'TAGS': 'tags',
    'ADDED': 'added',
    'title': 'title',
    'description': 'description',
    'list': 'list_name',
}
# The page of the task shows both, so the first value of one says nothing.
_FIRST_LEFT_OUT = ('ID', 'ADDED')
# The most characters of an event type in a headline.
_KIND_LIMIT = 60


class HistoryPage:
    """The events of one task, open or closed, the newest first.

    Parameters
    ----------
    history : Answer[History]
        The history of the task, or the refusal of its read.
    is_subtask : bool
        Whether the page names the task as a subtask.
    """

    def __init__(
        self, history: Answer[History], *, is_subtask: bool = False
    ) -> None:
        self._history = history
        self._is_subtask = is_subtask

    @property
    def banner(self) -> str:
        """The refusal of the read, then each warning, cut to a length."""
        return short_banner_text(messages(self._history))

    @property
    def heading(self) -> str:
        """What the page is, and the title of the task."""
        if self._history.value is None or not self._history.value.title:
            return self._name
        return one_line(f'{self._name}: {self._history.value.title}')

    @property
    def _name(self) -> str:
        """What the page is."""
        return HEADINGS['subtask_history' if self._is_subtask else 'history']

    @property
    def note(self) -> str:
        """What stands in place of events where the page has none."""
        if self._history.value is None or self._shown_events:
            return ''
        return f'The journal holds no history of this {self._holder}.'

    @property
    def _holder(self) -> str:
        """What has the history, as one word."""
        return 'subtask' if self._is_subtask else 'task'

    @property
    def blocks(self) -> tuple['EventBlock', ...]:
        """A block for each event that the page shows."""
        return tuple(event.block for event in self._shown_events)

    @property
    def _shown_events(self) -> list['_Event']:
        """Each event that says something to the user."""
        return [event for event in self._events if not event.is_id_alone]

    @property
    def _events(self) -> Iterator['_Event']:
        """Each event of the history, in its order."""
        if self._history.value is not None:
            yield from map(_Event, self._history.value.events)


@dataclass(frozen=True)
class EventBlock:
    """One event: its day, what it did, and the lines of its details.

    `writer` ends the line of the headline. It is empty where the record
    names no writer.
    """

    day: str
    headline: str
    details: tuple[Entry, ...]
    writer: str


class _Event:
    """One event of a history, as the block of a page."""

    def __init__(self, event: HistoryEvent) -> None:
        self._event = event

    @property
    def is_id_alone(self) -> bool:
        """Whether the event only gives an id to a task without one.

        It can be the only event of a task, and the page then has no block.
        """
        return (
            self._event.kind == UPDATED_EVENT
            and not self._event.reopen
            and not self._event.attrs
            and self._event.changes.keys() == {'ID'}
            and not self._shown_changes
        )

    @property
    def _shown_changes(self) -> dict[str, tuple[str | None, str | None]]:
        """The old and the new value of each field that the page shows."""
        return {
            name: step
            for name, step in self._event.changes.items()
                if self._shows(name, *step)
        }  # fmt: skip

    def _shows(self, name: str, old: str | None, new: str | None) -> bool:
        """Whether a change says more than the page does without it.

        A completion that reschedules a task makes its own day the entry day,
        and the headline gives that day.
        """
        if (
            name == 'ADDED'
            and self._event.kind == COMPLETED_EVENT
            and new == self._event.day
        ):
            return False
        if name == 'description' and old is None and new is not None:
            return bool(new.strip())
        return bool(old) or name not in _FIRST_LEFT_OUT

    @property
    def block(self) -> EventBlock:
        """The texts of the event."""
        return EventBlock(
            self._event.day, self._headline, self._details, self._writer
        )

    @property
    def _writer(self) -> str:
        """What the end of the headline says of the writer, if anything."""
        return one_line(f' · {self._names}') if self._names else ''

    @property
    def _names(self) -> str:
        """The actor and the front end, as far as the record names them.

        A front end alone stands behind `via`, so that it reads as no person.
        """
        if self._event.actor and self._event.front_end:
            return f'{self._event.actor}, {self._event.front_end}'
        if self._event.front_end:
            return f'via {self._event.front_end}'
        return self._event.actor or ''

    @property
    def _headline(self) -> str:
        """What the event did to the task, in a word or two."""
        if self._event.reopen:
            return HEADLINES['reopened']
        if self._event.kind == COMPLETED_EVENT and not self._event.closes:
            return HEADLINES['completed_open']
        if self._event.kind in _KINDS:
            return HEADLINES[_KINDS[self._event.kind]]
        # A quote inside the type cannot end the `repr` of it. The cut comes
        # before the `repr`, because a later cut could part an escape.
        return one_line(f'{HEADLINES["unknown"]} {self._short_kind!r}')

    @property
    def _short_kind(self) -> str:
        """The event type, cut to a length."""
        return shortened(self._event.kind, _KIND_LIMIT)

    @property
    def _details(self) -> tuple[Entry, ...]:
        """The lines of the changes, then those of the attributes."""
        return (*self._changes, *self._attributes)

    @property
    def _changes(self) -> Iterator[Entry]:
        """The lines of each changed field that the page shows."""
        for name, (old, new) in self._shown_changes.items():
            step = _step(old, new)
            if name in _FIELDS:
                yield from _lines(f'{LABELS[_FIELDS[name]]}  ', step)
            else:
                yield from _lines('', f'{one_line(name)}  {step}')

    @property
    def _attributes(self) -> Iterator[Entry]:
        """The lines of the note, then those of each other attribute."""
        if 'note' in self._event.attrs:
            yield from _lines('', self._event.attrs['note'])
        for name, value in self._event.attrs.items():
            if name != 'note':
                yield from _lines('', f'{one_line(name)}={value}')


def _step(old: str | None, new: str | None) -> str:
    """The old and the new value of a field, or the one that there is.

    The arrow has a line of its own where a value has several lines.
    """
    after = 'none' if new is None else new
    if old is None:
        return after
    gap = '\n' if '\n' in f'{old}{after}' else ' '
    return f'{old}{gap}→{gap}{after}'


def _lines(mark: str, text: str) -> Iterator[Entry]:
    """The first line of `text` behind its mark, and each later one below."""
    first, *later = many_lines(text).split('\n')
    yield Entry(mark, first)
    for line in later:
        yield Entry(INDENT, line)
