"""Read the history of one task from the journal (ADR 0022).

`TaskHistory` resolves a selector against the journal, not the lists,
so a finished task stays in reach. `StreamSelection` finds the stream a
selector names among the `TaskStream`s of the journal, one per task.
`HistoryEntry` holds one entry of the history, and `JournalEvent` names
the values of one event.

Each form is a view that reads the history through its attributes:
`HistoryView` lays it out as text, and `HistoryJsonView` as JSON.
"""

from datetime import date, datetime, tzinfo
from functools import cached_property
from json import dumps
from operator import attrgetter
from typing import Any

from batconf import Configuration

from .journal import COMPLETED_EVENT, SCRATCHED_EVENT, Journal
from .lists import TodoSource
from .parser import ANCESTRY_SEPARATOR
from .selector import Selector

# The text form of a history indents each level by two spaces.
_INDENT = '  '
# What separates the values of a candidate line in a refusal.
_GAP = '  '
# A history lists each event of these kinds, with attributes or without.
CLOSE_KINDS = (COMPLETED_EVENT, SCRATCHED_EVENT)


class TaskHistory:
    """One task's history, read from the journal (ADR 0022).

    The selector names one stream: its id, or a case-insensitive part of
    the current title of the task. The journal keeps a finished task
    after its block leaves the list, so a history still reaches it.
    """

    def __init__(
        self,
        journal: Journal,
        selector: str,
        zone: tzinfo | None,
    ) -> None:
        self._journal = journal
        self._selector = selector
        self._zone = zone

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        selector: str,
    ) -> 'TaskHistory':
        """Build the history `selector` names from a configuration.

        The zone of the clock decides the local day of each event.
        """
        source = TodoSource.from_config(conf)
        return cls(source.journal, selector, now.tzinfo)

    @property
    def task_id(self) -> str:
        """The id of the task: its stream id after `task/`."""
        return self._stream.task_id

    @cached_property
    def _stream(self) -> 'TaskStream':
        """The stream the selector names.

        Cached: each view reads it several times, and each search builds
        every stream of the journal.

        Raises
        ------
        ValueError
            The selector names no stream, or several.
        SelectionError
            The selector is empty.
        """
        return StreamSelection(self._streams, self._selector).stream

    @property
    def _streams(self) -> list['TaskStream']:
        """Every stream of the journal, read in the zone of the history."""
        return TaskStream.from_journal(self._journal, self._zone)

    @property
    def title(self) -> str | None:
        """The current title of the task.

        None when the stream holds no event of the task's own.
        """
        return self._stream.title

    @property
    def entries(self) -> list['HistoryEntry']:
        """Each close and reopen, and each other event with attributes.

        Only the events of the task's own are listed. A completion and a
        scratch each close the task. Newest first: by day, then the
        later event in the journal first.
        """
        return sorted(self._listed, key=attrgetter('day'), reverse=True)

    @property
    def _listed(self) -> list['HistoryEntry']:
        """Each entry that the history lists, the last in the journal first."""
        return [
            entry
            for entry in self._own_entries
                if entry.kind in CLOSE_KINDS or entry.reopen or entry.attrs
        ][::-1]  # fmt: skip

    @property
    def _own_entries(self) -> list['HistoryEntry']:
        """Each event of the task's own as an entry, in journal order."""
        return [
            HistoryEntry(event, self._zone)
            for event in self._stream.own_events
        ]


class StreamSelection:
    """The stream of the journal a selector names (ADR 0022).

    A stream id narrows out every title match. Otherwise a
    case-insensitive part of the current title names each stream whose
    title holds it.
    """

    def __init__(self, streams: list['TaskStream'], selector: str) -> None:
        self._streams = streams
        self._selector = selector

    @property
    def stream(self) -> 'TaskStream':
        """The one stream the selector names.

        Raises
        ------
        ValueError
            The selector names no stream, or several. Several are named
            one per line: the id, the day of the last event and the
            title, newest first.
        SelectionError
            The selector is empty.
        """
        if not self.candidates:
            raise ValueError(
                f'no task in the journal matches {self._selector!r}'
            )
        if len(self.candidates) > 1:
            raise ValueError(
                f'{self._selector!r} matches {len(self.candidates)} tasks in '
                f'the journal:\n{self._choices}'
            )
        return self.candidates[0]

    @cached_property
    def candidates(self) -> list['TaskStream']:
        """Every stream the selector names, in journal order.

        Cached: `stream` reads it several times, and each search reads the
        title of every stream.

        Raises
        ------
        SelectionError
            The selector is empty.
        """
        return Selector(self._selector).matches(self._streams)

    @property
    def _choices(self) -> str:
        """Each candidate on a line: its id, its day and its title."""
        return '\n'.join(
            f'{stream.task_id}{_GAP}{stream.day}{_GAP}{stream.title}'
            for stream in self._newest
        )

    @property
    def _newest(self) -> list['TaskStream']:
        """The candidates, the one with the newest last event first."""
        return sorted(
            self.candidates, key=attrgetter('day', 'seq'), reverse=True
        )


class TaskStream:
    """One task's stream: its events, in journal order (ADR 0014).

    An old journal can also hold the close of a child on the stream.
    Every other event is the task's own.
    """

    def __init__(
        self,
        stream_id: str,
        events: list[dict[str, Any]],
        zone: tzinfo | None,
    ) -> None:
        self._raw_stream_id = stream_id
        self._raw_events = events
        self._zone = zone

    @classmethod
    def from_journal(
        cls, journal: Journal, zone: tzinfo | None
    ) -> list['TaskStream']:
        """Every stream of `journal`, in the order of their first event.

        `zone` decides the local day of each event.
        """
        return [
            cls(stream_id, events, zone)
            for stream_id, events in journal.streams.items()
        ]

    @property
    def task_id(self) -> str:
        """The id of the task: the stream id after `task/`."""
        return self._raw_stream_id.removeprefix('task/')

    @property
    def title(self) -> str | None:
        """The current title of the task.

        None when the stream holds no event of the task's own.
        """
        return self._last_own.title if self._last_own else None

    @property
    def _last_own(self) -> 'JournalEvent | None':
        """The last event of the task's own, or None."""
        return next(reversed(self.own_events), None)

    @property
    def own_events(self) -> list['JournalEvent']:
        """The events of the task's own, in journal order."""
        return [
            event
            for event in self._events
                if event.own
        ]  # fmt: skip

    @property
    def _events(self) -> list['JournalEvent']:
        """Every event of the stream, in journal order."""
        return [JournalEvent(raw) for raw in self._raw_events]

    @property
    def day(self) -> date:
        """The day of the last event, as a history entry reads it."""
        return HistoryEntry(self._events[-1], self._zone).day

    @property
    def seq(self) -> int:
        """The place of the last event in the journal."""
        return self._events[-1].seq

    @property
    def closed(self) -> bool:
        """Whether the last event of the task's own closes the task."""
        return self._last_own is not None and self._last_own.closes

    @property
    def snapshot(self) -> dict[str, Any] | None:
        """The snapshot of the last event of the task's own, or None."""
        return self._last_own.snapshot if self._last_own else None

    @property
    def list_name(self) -> str:
        """The list the snapshot of the last event of its own names."""
        return self.own_events[-1].list_name

    @property
    def nested(self) -> bool:
        """Whether the last event of the task's own places it under another."""
        return self._last_own is not None and self._last_own.nested

    @property
    def parent_id(self) -> str | None:
        """The id of the parent its add names, or None."""
        return next(
            (
                event.parent_id
                for event in self.own_events
                    if event.parent_id is not None
            ),
            None,
        )  # fmt: skip

    @property
    def parent_path(self) -> str:
        """The path of the parent, as the last event of a subtask has it."""
        return self.own_events[-1].parent_path


class HistoryEntry:
    """One event of a history: its kind, its day and its attributes."""

    def __init__(self, event: 'JournalEvent', zone: tzinfo | None) -> None:
        self._event = event
        self._zone = zone

    @property
    def kind(self) -> str:
        """The event type."""
        return self._event.kind

    @property
    def day(self) -> date:
        """The day the event is for.

        The `completed_on` of a completion or a scratch. The local day
        of `occurred_at` for any other event, and for a close that
        predates `completed_on`.
        """
        return (
            self._event.completed_on
            or self._event.occurred_at.astimezone(self._zone).date()
        )

    @property
    def attrs(self) -> dict[str, str]:
        """The attributes, in recorded order."""
        return self._event.attrs

    @property
    def reopen(self) -> bool:
        """Whether the event reopens the task: done turns false."""
        return self._event.reopen


class JournalEvent:
    """One event of the journal, each value that a reader needs by name.

    `raw` is the record as the journal holds it. A record can lack a
    payload key, because its event type or its age leaves the key out.
    """

    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw = raw

    @property
    def own(self) -> bool:
        """Whether the event is the task's own.

        An old journal marks the close of a child with `checklist_item`.
        """
        return not self._payload.get('checklist_item')

    @property
    def _payload(self) -> dict[str, Any]:
        """The part of the record that its event type shapes."""
        return self.raw['payload']

    @property
    def seq(self) -> int:
        """The place of the event in the journal."""
        return self.raw['seq']

    @property
    def kind(self) -> str:
        """The event type."""
        return self.raw['type']

    @property
    def completed_on(self) -> date | None:
        """The day a close is for, or None where the record holds none."""
        if self._raw_completed_on is None:
            return None
        return date.fromisoformat(self._raw_completed_on)

    @property
    def _raw_completed_on(self) -> str | None:
        """The day as the record spells it. Absent reads as none."""
        return self._payload.get('completed_on')

    @property
    def occurred_at(self) -> datetime:
        """The instant of the event."""
        return datetime.fromisoformat(self.raw['occurred_at'])

    @property
    def attrs(self) -> dict[str, str]:
        """The attributes, in recorded order. Absent reads as none."""
        return self._payload.get('attrs', {})

    @property
    def reopen(self) -> bool:
        """Whether the event reopens the task: done turns false."""
        return self._delta.get('done') == [True, False]

    @property
    def _delta(self) -> dict[str, Any]:
        """The old and the new value of each change. Absent reads as none."""
        return self._payload.get('delta', {})

    @property
    def title(self) -> str:
        """The title the event leaves the task with.

        The snapshot title, with the title delta applied.
        """
        if self._title_delta:
            return self._title_delta[1]
        return self._snapshot_title

    @property
    def _title_delta(self) -> list[str] | None:
        """The old and the new title, or None without a rename."""
        return self._delta.get('title')

    @property
    def _snapshot_title(self) -> str:
        """The title as the snapshot records it."""
        return self.snapshot['title']

    @property
    def snapshot(self) -> dict[str, Any]:
        """The task as the event records it."""
        return self._payload['snapshot']

    @property
    def closes(self) -> bool:
        """Whether the event closes the task.

        A scratch closes it, and so does a completion that does not
        reschedule it.
        """
        if self.kind == SCRATCHED_EVENT:
            return True
        return self.kind == COMPLETED_EVENT and 'DUE' not in self._delta

    @property
    def list_name(self) -> str:
        """The list the snapshot names."""
        return self.snapshot['list']

    @property
    def nested(self) -> bool:
        """Whether the event places the task under another.

        Its ancestry is a path longer than its snapshot title. An event
        without an ancestry, such as the add of a subtask, reads as not
        nested.
        """
        if self._ancestry is None:
            return False
        return self._ancestry != self._snapshot_title

    @property
    def _ancestry(self) -> str | None:
        """The path of titles to the task. Absent reads as none."""
        return self._payload.get('ancestry')

    @property
    def parent_id(self) -> str | None:
        """The id of the parent the record names, or None."""
        return self._payload.get('parent')

    @property
    def parent_path(self) -> str:
        """The path of titles to the parent. Only a nested event has one."""
        return self._payload['ancestry'].removesuffix(
            f'{ANCESTRY_SEPARATOR}{self._snapshot_title}'
        )


class HistoryView:
    """A history rendered for a terminal: a header, then the entries."""

    def __init__(self, history: TaskHistory) -> None:
        self._history = history

    @property
    def text(self) -> str:
        """The header, then each entry. Without a trailing newline."""
        return '\n'.join([self._header, *self._entry_lines])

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
