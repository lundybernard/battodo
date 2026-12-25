"""The state of each list, as the events of a journal leave it (ADR 0009).

The state comes from events alone. This module reads no list file.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from operator import attrgetter
from typing import Any

from .journal import (
    ADDED_EVENT,
    COMPLETED_EVENT,
    SCRATCHED_EVENT,
    UPDATED_EVENT,
)
from .journal_event import JournalEvent
from .list_header import ListHeader
from .parser import FIELD_NAMES, OPEN_HEADING

# The type of the event that records the full state of one list.
IMPORTED_EVENT = 'ListImported'
# The type of the event that changes the title or the mark of one list.
LIST_UPDATED_EVENT = 'ListUpdated'


class Projection:
    """Each list of a source, as the events of its journal leave it.

    The events can stand in any order: the time and the id of each event
    decide the order of the replay (ADR 0010).
    """

    def __init__(self, events: list[dict[str, Any]]) -> None:
        self._raw_events = events

    @cached_property
    def lists(self) -> dict[str, 'ListState']:
        """The state of each imported list, by the name of the list.

        Cached: one replay of the events answers every read.
        """
        state = SourceState()
        for change in self._changes:
            state.apply(change)
        return state.lists

    @property
    def _changes(self) -> list['TaskChange']:
        """The change of each event, in the order of the replay."""
        return sorted(self._own_changes, key=attrgetter('key'))

    @property
    def _own_changes(self) -> list['TaskChange']:
        """The change of each event that is its task's own."""
        return [
            TaskChange(event)
            for event in self._events
                if event.own
        ]  # fmt: skip

    @property
    def _events(self) -> list[JournalEvent]:
        """Each event, in the order of the journal."""
        return [JournalEvent(raw) for raw in self._raw_events]


class SourceState:
    """The lists and the tasks of a source, between two events.

    `lists` holds each imported list. A task that closed stays known, so
    that a later event finds it.
    """

    def __init__(self) -> None:
        self.lists: dict[str, ListState] = {}
        self._tasks: dict[str, TaskState] = {}

    def apply(self, change: 'TaskChange') -> None:
        """Change the state as one event says.

        An event of a type that this method does not know changes nothing.
        """
        if change.event.kind in self._methods:
            self._methods[change.event.kind](change)

    @property
    def _methods(self) -> dict[str, Callable[['TaskChange'], None]]:
        """The method that writes a change, by the type of its event."""
        return {
            IMPORTED_EVENT: self._import_list,
            LIST_UPDATED_EVENT: self._update_list,
            ADDED_EVENT: self._update,
            UPDATED_EVENT: self._update,
            COMPLETED_EVENT: self._complete,
            SCRATCHED_EVENT: self._scratch,
        }

    def _import_list(self, change: 'TaskChange') -> None:
        """Set the full state of one list, as the record holds it."""
        imported = ListState.from_snapshot(change.event.snapshot)
        self._forget(imported.name)
        self.lists[imported.name] = imported
        for task in imported.children:
            self._tasks.update(task.by_id)

    def _forget(self, list_name: str) -> None:
        """Drop each task that belongs to the list, a closed one too."""
        self._tasks = {
            task_id: task
            for task_id, task in self._tasks.items()
                if task.home_list.name != list_name
        }  # fmt: skip

    def _update_list(self, change: 'TaskChange') -> None:
        """Write the change into its list. No effect without an import."""
        name = change.event.snapshot['name']
        if name in self.lists:
            self.lists[name].edit(change.delta)

    def _update(self, change: 'TaskChange') -> None:
        """Write the change into its task."""
        task = self._task(change)
        if task is None:
            return
        task.edit(change.delta)
        task.identify(change.task_id)
        if change.moves:
            task.move(self._list(change.list_name))
        if change.event.reopen:
            task.reopen()

    def _task(self, change: 'TaskChange') -> 'TaskState | None':
        """The task of the event. None in a list with no import.

        A task that is not known starts from the snapshot of the event.
        """
        if change.task_id not in self._tasks:
            self._start(change)
        return self._tasks.get(change.task_id)

    def _start(self, change: 'TaskChange') -> None:
        """Take a new task from the snapshot, last in its home.

        A list with no import takes no task: its import holds them all.
        """
        home = self._home(change)
        if home is None:
            return
        task = TaskState.from_snapshot(change.event.snapshot, home)
        task.adopt(self._tasks)
        self._tasks.update(task.by_id)
        self._tasks[change.task_id] = task
        # A closed task stays out of its list until a reopen.
        if task.done:
            return
        home.take(task)

    def _home(self, change: 'TaskChange') -> 'ListState | TaskState | None':
        """The parent of a new task, or else its list.

        None for a list with no import. A task whose parent is not known
        goes to the top level, so that no open task is lost.
        """
        if change.event.parent_id in self._tasks:
            return self._tasks[change.event.parent_id]
        return self.lists.get(change.list_name)

    def _list(self, name: str) -> 'ListState':
        """The imported list of that name, or a new one outside `lists`.

        A task that moves to a list with no import leaves the lists.
        """
        return self.lists.get(name) or ListState(name, [OPEN_HEADING], [])

    def _complete(self, change: 'TaskChange') -> None:
        """Write a completion into its task."""
        task = self._task(change)
        if task is None:
            return
        if not change.event.closes:
            task.reschedule(change.delta)
            return
        task.complete()

    def _scratch(self, change: 'TaskChange') -> None:
        """Write a scratch into its task."""
        task = self._task(change)
        if task is not None:
            task.scratch()


class TaskChange:
    """One event, as the change that it makes to a source."""

    def __init__(self, event: JournalEvent) -> None:
        self.event = event

    @property
    def key(self) -> tuple[datetime, str]:
        """The place of the event in the replay: its time, then its id."""
        return self.event.occurred_at, self.event.raw['event_id']

    @property
    def task_id(self) -> str:
        """The id of the task: the stream id after `task/`."""
        return self.event.raw['stream_id'].removeprefix('task/')

    @property
    def list_name(self) -> str:
        """The list that the event leaves the task in.

        Empty for an old snapshot that names no list.
        """
        if self.moves:
            return self.delta['list'][1]
        return self.event.snapshot.get('list', '')

    @property
    def moves(self) -> bool:
        """Whether the event names a new list for the task."""
        return 'list' in self.delta

    @property
    def delta(self) -> dict[str, Any]:
        """The old and the new value of each change. Absent reads as none."""
        return self.event.raw['payload'].get('delta', {})


@dataclass(eq=False)
class ListState:
    """One list: its name, its top-level tasks, and the lines around them.

    `header` holds the lines before the first task, and `footer` the lines
    after the last one. `parked` says whether the list opts out of views.
    """

    name: str
    header: list[str]
    footer: list[str]
    children: list['TaskState'] = field(default_factory=list)
    parked: bool = False

    @classmethod
    def from_snapshot(cls, snapshot: dict[str, Any]) -> 'ListState':
        """The list, as the record of its import holds it."""
        state = cls(
            snapshot['name'],
            list(snapshot['header']),
            list(snapshot['footer']),
        )
        state.children = [
            TaskState.from_snapshot(child, state)
            for child in snapshot['children']
        ]
        state.parked = bool(state.marked_lines)
        return state

    @property
    def marked_lines(self) -> list[str]:
        """Each line of the header or the footer that holds a parked mark."""
        return ListHeader([*self.header, *self.footer]).marked_lines

    @property
    def title(self) -> str | None:
        """The title that the header holds, or None without one."""
        return ListHeader(self.header).title

    def edit(self, delta: dict[str, Any]) -> None:
        """Write the title and the parked state that `delta` changes.

        The edit replaces `header` and `footer`, so a shallow copy of the
        state can take it.
        """
        if 'title' in delta:
            self.header = ListHeader(self.header).titled(delta['title'][1])
        if 'parked' in delta:
            self._park(delta['parked'][1])

    def _park(self, parked: bool) -> None:
        """Set the state, and put its mark in the header or take out each."""
        self.parked = parked
        if parked:
            self.header = ListHeader(self.header).parked
            return
        self.header = ListHeader(self.header).unparked
        self.footer = ListHeader(self.footer).unparked

    def take(self, task: 'TaskState') -> None:
        """Put `task` last in the list.

        The first task goes directly under the last header line with
        text, where btodo adds it. The blank lines go to the footer.
        """
        while not self.children and not self.header[-1].strip():
            self.footer.insert(0, self.header.pop())
        self.children.append(task)

    def drop(self, task: 'TaskState') -> None:
        """Take `task` out of the list.

        An emptied list keeps one of the two blank lines that then meet,
        as it does when btodo removes the lines of a task.
        """
        self.children.remove(task)
        if not self.children and self._blank_pair:
            del self.footer[0]

    @property
    def _blank_pair(self) -> bool:
        """Whether a blank line ends the header and one starts the footer."""
        return [line.strip() for line in self._edge_lines] == ['', '']

    @property
    def _edge_lines(self) -> list[str]:
        """The last line of the header, and the first one of the footer."""
        return [*self.header[-1:], *self.footer[:1]]


@dataclass(eq=False)
class TaskState:
    """One task, with its subtasks as `children`, in the order of the list.

    `home` is the task or the list that the task belongs below. A task
    that left its list keeps its `home`.
    """

    title: str
    fields: dict[str, str]
    description: str | None
    done: bool
    home: 'ListState | TaskState'
    children: list['TaskState'] = field(default_factory=list)

    @classmethod
    def from_snapshot(
        cls,
        snapshot: dict[str, Any],
        home: 'ListState | TaskState',
    ) -> 'TaskState':
        """The task below `home`, with its subtasks, as an event holds it."""
        state = cls(
            snapshot['title'],
            dict(snapshot['fields']),
            snapshot.get('description'),
            snapshot['done'],
            home,
        )
        state.children = [
            cls.from_snapshot(child, state)
            for child in snapshot.get('children', [])
        ]
        return state

    @property
    def by_id(self) -> dict[str, 'TaskState']:
        """The task and each task below it that has an id, by that id."""
        task_id = self.fields.get('ID')
        found = {task_id: self} if task_id else {}
        for child in self.children:
            found.update(child.by_id)
        return found

    @property
    def home_list(self) -> ListState:
        """The list that the task belongs to, at any depth."""
        if isinstance(self.home, ListState):
            return self.home
        return self.home.home_list

    def adopt(self, known: dict[str, 'TaskState']) -> None:
        """Put each known task in the place of its copy below this task.

        A known task keeps its own state and its own subtasks: its events
        changed them. A subtask that only the copy holds is lost.
        """
        copies, self.children = self.children, []
        for copy in copies:
            if copy.fields.get('ID') in known:
                known[copy.fields['ID']].join(self)
            else:
                copy.join(self)
                copy.adopt(known)

    def join(self, parent: 'TaskState') -> None:
        """Go last below `parent`, and out of the old home."""
        if self._held:
            self.home.drop(self)
        self.home = parent
        parent.take(self)

    def take(self, task: 'TaskState') -> None:
        """Put `task` last below this task."""
        self.children.append(task)

    def drop(self, task: 'TaskState') -> None:
        """Take `task`, one of the subtasks, from below this task."""
        self.children.remove(task)

    def edit(self, delta: dict[str, Any]) -> None:
        """Write each title, description and field that `delta` changes.

        A list reads a title back without its outer spaces.
        """
        for name, (_, value) in delta.items():
            if name == 'title':
                self.title = value.strip()
            elif name == 'description':
                self.description = value
            elif name in FIELD_NAMES:
                self._set_field(name, value)

    def _set_field(self, name: str, value: str | None) -> None:
        """Set one field where it stands, or last. None removes it."""
        if value is None:
            self.fields.pop(name, None)
        else:
            self.fields[name] = value

    def move(self, home: ListState) -> None:
        """Make `home` the list of the task, and put the task last in it.

        A task that left its list stays out of the new one.
        """
        if home is self.home:
            return
        held = self._held
        if held:
            self.home.drop(self)
        self.home = home
        if held:
            home.take(self)

    @property
    def _held(self) -> bool:
        """Whether the home holds the task: it has not left."""
        return self in self.home.children

    def complete(self) -> None:
        """Check the box. A top-level task also leaves its list.

        A subtask leaves the tasks below it as they are.
        """
        self.done = True
        if isinstance(self.home, ListState):
            self._leave()

    def _leave(self) -> None:
        """Go out of the home, with each task of the block closed."""
        if self._held:
            self.home.drop(self)
            self.close()

    def close(self) -> None:
        """Check the box of the task and of each task below it."""
        self.done = True
        for child in self.children:
            child.close()

    def scratch(self) -> None:
        """Go out of the home, closed. The first close of a task counts."""
        if not self.done:
            self._leave()

    def reschedule(self, delta: dict[str, Any]) -> None:
        """Take the fields of the next occurrence, and lose the subtasks.

        No effect where the task left its home, or where it is not due on
        the day that `delta` replaces: an earlier event took it out or
        rescheduled it (ADR 0011). A completed subtask stays in its home,
        so it takes the fields too, and stays closed.
        """
        if self._held and self.fields.get('DUE') == delta['DUE'][0]:
            self.edit(delta)
            self.children = []

    def reopen(self) -> None:
        """Clear the box. A task that left its home goes last in it."""
        self.done = False
        if not self._held:
            self.home.take(self)

    def identify(self, task_id: str) -> None:
        """Give the task its id, where it carries none."""
        if not self.fields.get('ID'):
            self.fields['ID'] = task_id
