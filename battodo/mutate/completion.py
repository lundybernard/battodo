"""The write that closes a task, as done or as scratched."""

from datetime import date
from functools import cached_property
from itertools import pairwise
from pathlib import Path
from typing import Any

from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT
from ..parser import Ancestry, TaskNode, TodoDocument
from ..repeat import next_due
from ..task import Task
from .changeset import Changeset, Event, LogEntry
from .task_event import TaskEvent
from .task_id import TaskId


class Completion:
    """The close of a task: its completion, or its scratch (SCHEMA.md).

    A task is complete when all its children are, so checking the last
    open child completes the parent, and that may complete its own
    parent in turn. A repeating task stays open with a recomputed `DUE`
    and loses only its children, so it completes no parent. Once the
    top-level task is done its whole block goes. A scratch drops the
    block of the task without completing it: nothing cascades, and
    nothing is rescheduled.
    """

    def __init__(
        self,
        task: Task,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
    ) -> None:
        self._task = task
        self.attrs = attrs
        self._scratched = scratched

    def write(self) -> None:
        """Write the list, its log records and its events."""
        Changeset.from_mutation(self).write()

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        The text is read first, so its refusals come first.
        """
        text = self.text
        return {self.path: text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self._task.source.path

    @property
    def path(self) -> Path:
        """The list file that holds the task."""
        return self._task.path

    @property
    def text(self) -> str:
        """The list once the completion is written.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        ValueError
            An open subtask below the task repeats.
        RepeatError
            A completed recurring task carries a `[REPEAT:]` btodo cannot
            read.
        """
        self._refuse_repeating_subtask()
        return self.document.text

    def _refuse_repeating_subtask(self) -> None:
        """Refuse a completion that a repeating subtask holds open.

        A scratch completes nothing, so none is refused.
        """
        if self._scratched or not self._repeating_subtasks:
            return
        raise ValueError(
            f'{self._task.node.title!r} has a repeating subtask, '
            f'{self._subtask_name}: remove its repeat first with update '
            f'{self._subtask_selector} --repeat None'
        )

    @property
    def document(self) -> TodoDocument:
        """The task's list: lines stamped, checked off, or dropped."""
        lines = self.lines
        stamps = lines.stamps
        doc = TodoDocument(self._task.doc.text)
        for index, fields in stamps.items():
            doc.set_fields(index, fields)
        for index in lines.checked_off:
            doc.mark_done(index)
        doc.drop(lines.dropped)
        return doc

    @property
    def _repeating_subtasks(self) -> list[TaskNode]:
        """The open subtasks below the task that repeat, at any depth."""
        return self._task.node.repeating_subtasks

    @property
    def _subtask_name(self) -> str:
        """The title of the repeating subtask, and its id where it has one."""
        if not self._subtask.task_id:
            return repr(self._subtask.title)
        return f'{self._subtask.title!r} [ID:{self._subtask.task_id}]'

    @property
    def _subtask_selector(self) -> str:
        """What names the repeating subtask to an update."""
        return self._subtask.task_id or repr(self._subtask.title)

    @cached_property
    def lines(self) -> 'CompletionLines':
        """The lines the close stamps, checks off and drops.

        Cached: they draw new ids, and the events name the same ones.
        """
        return CompletionLines(
            self._task.ancestry,
            self.completed_on,
            self._scratched,
        )

    @property
    def _subtask(self) -> TaskNode:
        """The first repeating subtask, which the refusal names."""
        return self._repeating_subtasks[0]

    @property
    def completed_on(self) -> date:
        """The day the completion is for: the given day, or the clock's."""
        return self._task.today

    @property
    def entries(self) -> list[str]:
        """The completed-log records, deepest first."""
        return [LogEntry(event).text for event in self._closes]

    @property
    def events(self) -> list['Event']:
        """One `TaskCompleted` per completion, deepest first.

        A scratch records one `TaskScratched` instead.
        """
        return [*self.assignments, *self._closes]

    @property
    def _closes(self) -> list['Event']:
        """One event per completion, deepest first."""
        return [completion.event for completion in self.completions]

    @property
    def completions(self) -> list['TaskCompletion']:
        """One per task the completion finishes, deepest first.

        The recurrence takes the fields it gains. The attributes go to
        the named task alone.
        """
        lines = self.lines
        recurrence, gained = lines.recurrence, lines.recurrence_fields
        day, ancestries = self.completed_on, lines.ancestries
        list_name = self.path.stem
        return [
            TaskCompletion(
                ancestry,
                lines.ids[ancestry.node.raw_index],
                gained if ancestry.node is recurrence else {},
                day,
                list_name,
                self.attrs if ancestry is ancestries[0] else None,
                self._scratched,
            )
            for ancestry in ancestries
        ]

    @property
    def assignments(self) -> list['Event']:
        """The `TaskUpdated` of each closed task given a new id."""
        return [
            task_id.assignment(self.path.stem)
            for task_id in self.lines.assigned
        ]


class CompletionLines:
    """The lines a close edits: stamped, checked off, or dropped.

    `ancestry` holds the named task and every task above it, outermost
    first. `day` is the day the close is for. `scratched` marks a close
    that completes nothing.
    """

    def __init__(
        self,
        ancestry: list[TaskNode],
        day: date,
        scratched: bool = False,
    ) -> None:
        self.ancestry = ancestry
        self.day = day
        self.scratched = scratched

    @property
    def stamps(self) -> dict[int, dict[str, str]]:
        """The fields each line gains, by its index.

        A task still in the list gains the id of its stream. The
        recurrence gains its own fields as well.
        """
        recurrence = self.recurrence
        if recurrence is None:
            dropped = self.dropped
            return {
                index: {'ID': value}
                for index, value in self.ids.items()
                    if index not in dropped
            }  # fmt: skip
        index = recurrence.raw_index
        return {index: {**self.recurrence_fields, 'ID': self.ids[index]}}

    @property
    def recurrence_fields(self) -> dict[str, str]:
        """The fields the recurrence gains, or none without one.

        Its next due date, and on a top-level task the day as its
        `[ADDED:]`, so its age counts from the last completion.
        """
        rescheduled = self.rescheduled
        if rescheduled is None:
            return {}
        fields = {'DUE': rescheduled.isoformat()}
        if self.root_done:
            fields['ADDED'] = self.day.isoformat()
        return fields

    @property
    def _kept(self) -> list[Ancestry]:
        """The ancestry of each closed task whose line stays in the list."""
        return [
            ancestry
            for ancestry in self.ancestries
                if ancestry.node.raw_index not in self.dropped
        ]  # fmt: skip

    @property
    def checked_off(self) -> list[int]:
        """The lines whose box is checked, of the closed tasks that stay.

        A task that repeats stays open, so its box is not checked.
        """
        return [
            ancestry.node.raw_index
            for ancestry in self._kept
                if not ancestry.node.repeat
        ]  # fmt: skip

    @property
    def dropped(self) -> set[int]:
        """The lines that go: the finished block, a recurrence kept.

        The recurrence is the same task rescheduled, so it keeps its id
        and its notes. Its children do not carry over. A scratch drops
        the block of the named task.
        """
        if self.scratched:
            return self.ancestry[-1].block
        recurrence = self.recurrence
        if recurrence is not None:
            return set().union(*(child.block for child in recurrence.children))
        if self.root_done:
            return self.root.block
        return set()

    @property
    def root_done(self) -> bool:
        """Whether the close finishes the top-level task."""
        return not self.ancestries[-1].nested

    @property
    def ids(self) -> dict[int, str]:
        """The id of each task the close finishes, by its line.

        A task with no id takes a new one. The first read draws every new
        id, deepest first, also where the reader looks up one line.
        """
        return {
            index: task_id.value for index, task_id in self._task_ids.items()
        }

    @property
    def assigned(self) -> list[TaskId]:
        """Each new id that a line of the list takes, deepest first.

        A block that goes keeps no line to carry an id, so it takes none.
        """
        return [
            task_id
            for index, task_id in self._task_ids.items()
                if index in self.stamps
                and task_id.new
        ]  # fmt: skip

    @cached_property
    def _task_ids(self) -> dict[int, TaskId]:
        """The `TaskId` of each task the close finishes, by its line.

        Deepest first. Cached: each one holds the id that it draws.
        """
        return {
            ancestry.node.raw_index: TaskId(ancestry.node)
            for ancestry in self.ancestries
        }

    @property
    def rescheduled(self) -> date | None:
        """The next due date of the recurrence, or None without one.

        Raises
        ------
        RepeatError
            Its `[REPEAT:]` does not read.
        """
        recurrence = self.recurrence
        if recurrence is None:
            return None
        return next_due(recurrence.fields['REPEAT'], self.day)

    @property
    def recurrence(self) -> TaskNode | None:
        """The task the close reschedules, or None.

        The last task the close finishes, where it repeats. A scratch
        reschedules nothing.
        """
        last = self.ancestries[-1].node
        return last if last.repeat and not self.scratched else None

    @property
    def root(self) -> TaskNode:
        """The top-level task of the block."""
        return self.ancestry[0]

    @property
    def ancestries(self) -> list[Ancestry]:
        """The ancestry of the task and of each ancestor it finishes.

        Deepest first, which is the order the closes are logged. A
        scratch finishes no ancestor, and a repeating task stays open,
        so it finishes no ancestor either.
        """
        return [
            Ancestry(self.ancestry[:size])
            for size in range(len(self.ancestry), self._still_open, -1)
        ]

    @property
    def _still_open(self) -> int:
        """How many tasks at the top of the ancestry the close leaves open."""
        if self.scratched:
            return len(self.ancestry) - 1
        return max(self._stops, default=-1) + 1

    @property
    def _stops(self) -> list[int]:
        """The depth of each parent that its child's close leaves open."""
        return [
            depth
            for depth, (parent, child) in enumerate(pairwise(self.ancestry))
                if child.repeat
                or not all(c.done or c is child for c in parent.children)
        ]  # fmt: skip


class TaskCompletion:
    """One task a completion finishes, as its `TaskCompleted` records it.

    `task_id` names its stream, also where the task had no `[ID:]`.
    `recurrence_fields` holds the fields that a task the completion
    reschedules gains, and is empty for every other task. `day` is the
    day the completion is for, and `list_name` the stem of the list that
    holds the task. `attrs` holds the attributes of the named task, and None
    for every other task. `scratched` marks the close of a task that is
    not completed.
    """

    def __init__(
        self,
        ancestry: Ancestry,
        task_id: str,
        recurrence_fields: dict[str, str],
        day: date,
        list_name: str,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
    ) -> None:
        self._ancestry = ancestry
        self._task_id = task_id
        self._recurrence_fields = recurrence_fields
        self._day = day
        self._list_name = list_name
        self._attrs = attrs
        self._scratched = scratched

    @property
    def event(self) -> Event:
        """The delta, the task as it was, its path, its day.

        A close records the path of a top-level task too. The named task
        also carries its attributes.
        """
        return TaskEvent(
            self._event_type,
            self._task_id,
            self._ancestry.node,
            self._list_name,
            delta=self._delta,
            path=self._ancestry.path,
            attrs=self._attrs,
            details={'completed_on': self._day.isoformat()},
        ).event

    @property
    def _event_type(self) -> str:
        """The type of the close: a completion or a scratch."""
        return SCRATCHED_EVENT if self._scratched else COMPLETED_EVENT

    @property
    def _delta(self) -> dict[str, list[Any]]:
        """The done or the removal, then each field the task gains."""
        return {**self._change, **self._gained}

    @property
    def _change(self) -> dict[str, list[Any]]:
        """The done, or the removal of a scratch."""
        return {'removed' if self._scratched else 'done': [False, True]}

    @property
    def _gained(self) -> dict[str, list[Any]]:
        """Each field the task gains, against the value it replaces."""
        return {
            name: [self._ancestry.node.fields.get(name), value]
            for name, value in self._recurrence_fields.items()
        }
