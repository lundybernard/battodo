"""Read the history of one task from the journal (ADR 0022).

`TaskHistory` resolves a selector against the journal, not the lists,
so a finished task stays in reach. `StreamSelection` finds the stream a
selector names among the `TaskStream`s of the journal, one per task.
`HistoryEntry` holds one entry of the history. No class here lays a
history out: each form reads it through its attributes.
"""

from datetime import date, datetime, tzinfo
from functools import cached_property
from operator import attrgetter
from typing import Any

from batconf import Configuration

from .journal import (
    ADDED_EVENT,
    COMPLETED_EVENT,
    SCRATCHED_EVENT,
    UPDATED_EVENT,
    Journal,
)
from .journal_event import JournalEvent
from .lists import TodoSource
from .projection import ListState, TaskChange, TaskState
from .refusal import RefusalError
from .selector import SelectionError, Selector
from .shown_text import shown_lines

# What separates the values of a candidate line in a refusal.
_GAP = '  '
# A history lists each event of these kinds, with attributes or without.
CLOSE_KINDS = (COMPLETED_EVENT, SCRATCHED_EVENT)
# A replay writes the delta of these kinds into a closed task.
_EDIT_KINDS = (ADDED_EVENT, UPDATED_EVENT)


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

    def require_id(self) -> None:
        """Refuse a selector that is not the id of a task of the journal.

        Raises
        ------
        SelectionError
            The selector is empty, or no task has it as its id.
        """
        self._selection.require_id()

    @property
    def task_id(self) -> str:
        """The id of the task: its stream id after `task/`."""
        return self._stream.task_id

    @cached_property
    def _stream(self) -> 'TaskStream':
        """The stream the selector names.

        Cached: each view reads it several times.

        Raises
        ------
        RefusalError
            The selector names no stream, or several.
        SelectionError
            The selector is empty.
        """
        return self._selection.stream

    @cached_property
    def _selection(self) -> 'StreamSelection':
        """The streams of the journal that the selector reaches.

        Cached: each search builds every stream of the journal.
        """
        return StreamSelection(self._streams, self._selector)

    @property
    def _streams(self) -> list['TaskStream']:
        """Every task stream of the journal, in the zone of the history."""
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

    @property
    def every_entry(self) -> list['HistoryEntry']:
        """Each event of the task's own, in the order of `entries`."""
        return sorted(self._own_entries, key=attrgetter('day'))[::-1]


class StreamSelection:
    """The stream of the journal a selector names (ADR 0022).

    A stream id narrows out every title match. Otherwise a
    case-insensitive part of the current title names each stream whose
    title holds it.
    """

    def __init__(self, streams: list['TaskStream'], selector: str) -> None:
        self._streams = streams
        self._selector = selector

    def require_id(self) -> None:
        """Refuse a selector that is the id of no stream.

        Raises
        ------
        SelectionError
            The selector is empty, or no stream has it as its id.
        """
        if not any(
            stream.task_id == self._selector for stream in self.candidates
        ):
            raise SelectionError(
                f'no task in the journal has the id {self._selector!r}',
                field='selector',
            )

    @property
    def stream(self) -> 'TaskStream':
        """The one stream the selector names.

        Raises
        ------
        RefusalError
            The selector names no stream, or several. Several are named
            one per line: the id, the day of the last event and the
            title, newest first.
        SelectionError
            The selector is empty.
        """
        if not self.candidates:
            raise RefusalError(
                f'no task in the journal matches {self._selector!r}',
                field='selector',
            )
        if len(self.candidates) > 1:
            raise RefusalError(
                f'{self._selector!r} matches {len(self.candidates)} tasks in '
                f'the journal:\n{self._choices}',
                field='selector',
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
        return shown_lines(
            [
                f'{stream.task_id}{_GAP}{stream.day}{_GAP}{stream.title}'
                for stream in self._newest
            ]
        )

    @property
    def _newest(self) -> list['TaskStream']:
        """The candidates, the one with the newest last event first."""
        return _newest_first(self.candidates)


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
    def closed_from_journal(
        cls, journal: Journal, zone: tzinfo | None
    ) -> list['TaskStream']:
        """The stream of each closed task, the newest last event first."""
        return _newest_first(
            [
                stream
                for stream in cls.from_journal(journal, zone)
                    if stream.closed
            ]
        )  # fmt: skip

    @classmethod
    def from_journal(
        cls, journal: Journal, zone: tzinfo | None
    ) -> list['TaskStream']:
        """Every task stream of `journal`, in the order of their first event.

        The stream of an imported list is not a task. `zone` decides the
        local day of each event.
        """
        return [
            cls(stream_id, events, zone)
            for stream_id, events in journal.streams.items()
                if stream_id.startswith('task/')
        ]  # fmt: skip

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
        """Whether the last close or reopen of the task's own closes it.

        A note or an update can follow a close where the journals of two
        hosts merge. It opens nothing.
        """
        return (
            self._last_transition is not None and self._last_transition.closes
        )

    @property
    def _last_transition(self) -> 'JournalEvent | None':
        """The last close or reopen of the task's own, or None."""
        return next(
            (
                change.event
                for change in reversed(self._changes)
                    if change.event.transition
            ),
            None,
        )  # fmt: skip

    @property
    def _changes(self) -> list[TaskChange]:
        """The change of each event of the task's own, in replay order."""
        return sorted(
            [TaskChange(event) for event in self.own_events],
            key=attrgetter('key'),
        )

    @property
    def snapshot(self) -> dict[str, Any] | None:
        """The task as its last close or reopen records it, or None.

        Each later change is in it, as the replay writes the change.
        """
        snapshot = None
        for change in self._changes:
            if change.event.transition:
                snapshot = change.event.snapshot
            elif snapshot and change.event.kind in _EDIT_KINDS:
                snapshot = _edited(snapshot, change)
        return snapshot

    @property
    def list_name(self) -> str:
        """The list the snapshot of a closed task names."""
        return (self.snapshot or {})['list']

    @property
    def nested(self) -> bool:
        """Whether the last close or reopen places the task under another."""
        return (
            self._last_transition is not None and self._last_transition.nested
        )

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
        """The path of the parent, as the last close of a subtask has it."""
        return (
            self._last_transition.parent_path if self._last_transition else ''
        )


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

        The day that the record holds, or else the local day of
        `occurred_at`.
        """
        return (
            self._event.day
            or self._event.occurred_at.astimezone(self._zone).date()
        )

    @property
    def actor(self) -> str | None:
        """Who wrote the record, or None: a label, and no proof (ADR 0038)."""
        return self._event.actor

    @property
    def front_end(self) -> str | None:
        """What the writer used: `cli`, `tui`, `unknown`, or None."""
        return self._event.front_end

    @property
    def attrs(self) -> dict[str, str]:
        """The attributes, in recorded order."""
        return self._event.attrs

    @property
    def reopen(self) -> bool:
        """Whether the event reopens the task: done turns false."""
        return self._event.reopen

    @property
    def closes(self) -> bool:
        """Whether the event closes the task.

        A completion that gives a repeating task its next due date does not.
        """
        return self._event.closes

    @property
    def changes(self) -> dict[str, tuple[Any, Any]]:
        """The old and the new value of each field, in recorded order.

        The description that an add gives the task comes last. `done` and
        `removed` are no fields of a task: the kind, `reopen` and `closes`
        say what they do.

        Raises
        ------
        ValueError
            The record holds a change that is not a list of two values.
        """
        return {
            name: step
            for name, step in self._steps.items()
                if name not in ('done', 'removed')
        }  # fmt: skip

    @property
    def _steps(self) -> dict[str, tuple[Any, Any]]:
        """The two values of each recorded change, in recorded order."""
        return {
            name: _step(name, values)
            for name, values in self._recorded.items()
        }

    @property
    def _recorded(self) -> dict[str, Any]:
        """The record of each change, then that of the first description."""
        if self._event.first_description is None:
            return self._event.delta
        return {
            **self._event.delta,
            'description': [None, self._event.first_description],
        }


def _step(name: str, values: Any) -> tuple[Any, Any]:
    """The old and the new value in the record of the change of `name`."""
    if isinstance(values, list) and len(values) == 2:
        old, new = values
        return old, new
    raise ValueError(f'the change of {name!r} is not a list of two values')


def _newest_first(streams: list['TaskStream']) -> list['TaskStream']:
    """The streams by the day of the last event, then by its place."""
    return sorted(streams, key=attrgetter('day', 'seq'), reverse=True)


def _edited(snapshot: dict[str, Any], change: TaskChange) -> dict[str, Any]:
    """The snapshot with one change in it, as the replay makes the change."""
    # An edit reads no home, so an empty list stands in for it.
    home = ListState('', [], [])
    state = TaskState.from_snapshot(snapshot, home)
    state.edit(change.delta)
    # Without a move, the other host can name a list that the task left.
    moved = {'list': change.list_name} if change.moves else {}
    return {
        **snapshot,
        **moved,
        'title': state.title,
        'fields': state.fields,
        'description': state.description,
    }
