"""The write that closes a task, as done or as scratched."""

from datetime import date
from functools import cached_property
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

from ..author import Author
from ..journal import COMPLETED_EVENT, SCRATCHED_EVENT, Event
from ..lists import TodoSource
from ..parser import Ancestry, TaskNode, TodoDocument
from ..refusal import LastSubtaskError, RepeatingSubtaskError
from ..repeat import next_due
from .changeset import Changeset, LogEntry
from .task_event import TaskEvent
from .task_id import TaskId
from .task_reference import TaskReference

# What the close of a subtask does where it also completes the top-level task.
LastSubtask = Literal['finish', 'refuse']


class Completion:
    """The close of a task: its completion, or its scratch (SCHEMA.md).

    A task is complete when all its children are, so checking the last
    open child completes the parent, and that may complete its own
    parent in turn. A repeating task stays open with a recomputed `DUE`
    and loses only its children, so it completes no parent. Once the
    top-level task is done its whole block goes. A scratch drops the
    block of the task without completing it: nothing cascades, and
    nothing is rescheduled. With `last_subtask` as 'refuse', the write
    refuses the close of a subtask that completes the top-level task
    (ADR 0043).
    """

    def __init__(
        self,
        task: TaskReference,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
        last_subtask: LastSubtask = 'finish',
    ) -> None:
        self._task = task
        self._attrs = attrs
        self._scratched = scratched
        self._last_subtask = last_subtask
        self.warnings: tuple[str, ...] = ()

    def write(self, author: Author) -> None:
        """Write the list, its log records and its events.

        Raises
        ------
        SelectionError, RefusalError, RepeatError
            As `lists` raises them, before the first write.
        """
        self.warnings = Changeset.from_mutation(self).write(author)

    @property
    def lists(self) -> dict[Path, str]:
        """The text of the list, by its path.

        The text is read first, so its refusals come first.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        RefusalError
            An open subtask below a completed task repeats.
        LastSubtaskError
            The caller refuses the close of a subtask that completes the
            top-level task, and this close is one.
        RepeatError
            A completed recurring task carries a `[REPEAT:]` btodo cannot
            read, or one whose next date passes the year 9999.
        """
        text = self._text
        return {self.path: text}

    @property
    def lists_read(self) -> dict[Path, str]:
        """The text of the list as the source read it, by its path."""
        return {self.path: self._task.doc.text}

    @property
    def source(self) -> Path:
        """The source directory of the task."""
        return self._task.source.path

    @property
    def path(self) -> Path:
        """The list file that holds the task.

        Raises
        ------
        SelectionError
            The selector does not name exactly one open task.
        """
        return self._task.path

    @property
    def task_id(self) -> str:
        """The id of the task that the close names, a new one included."""
        return self._lines.ids[self._task.node.raw_index]

    @property
    def _text(self) -> str:
        """The list once the completion is written."""
        self._refuse_repeating_subtask()
        self._refuse_last_subtask()
        return self._document.text

    def _refuse_repeating_subtask(self) -> None:
        """Refuse a completion that a repeating subtask holds open.

        A scratch completes nothing, so none is refused.
        """
        if self._scratched or not self._repeating_subtasks:
            return
        raise RepeatingSubtaskError(
            self._task.node.title,
            self._subtask_name,
            self._subtask_selector,
        )

    def _refuse_last_subtask(self) -> None:
        """Refuse a close that completes the top-level task, if asked to."""
        if self._last_subtask == 'finish' or not self._completes_root:
            return
        raise LastSubtaskError(
            self._root.title,
            self._root.task_id,
            repeats=bool(self._root.repeat),
            # The first ancestry is that of the top-level task itself.
            subtask_count=len(self._root.ancestries) - 1,
        )

    @property
    def _document(self) -> TodoDocument:
        """The task's list: lines stamped, checked off, or dropped."""
        doc = TodoDocument(self._task.doc.text)
        for index, fields in self._lines.stamps.items():
            doc.set_fields(index, fields)
        for index in self._lines.checked_off:
            doc.mark_done(index)
        doc.drop(self._lines.dropped)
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

    @property
    def _completes_root(self) -> bool:
        """Whether the close of a subtask completes the top-level task too."""
        return self._task.node is not self._root and self._lines.root_done

    @property
    def _root(self) -> TaskNode:
        """The top-level task that holds the task, or the task itself."""
        return self._task.ancestry[0]

    @cached_property
    def _lines(self) -> 'CompletionLines':
        """The lines the close stamps, checks off and drops.

        Cached: they draw new ids, and the events name the same ones.
        """
        return CompletionLines(
            self._task.source,
            self._task.ancestry,
            self._completed_on,
            self._scratched,
        )

    @property
    def _subtask(self) -> TaskNode:
        """The first repeating subtask, which the refusal names."""
        return self._repeating_subtasks[0]

    @property
    def _completed_on(self) -> date:
        """The day the completion is for: the given day, or the clock's."""
        return self._task.today

    @property
    def entries(self) -> list[str]:
        """The completed-log records, deepest first.

        Raises
        ------
        SelectionError, RepeatError
            As `lists` raises them.
        """
        return [LogEntry(event).text for event in self._closes]

    @property
    def events(self) -> list['Event']:
        """One `TaskCompleted` per completion, deepest first.

        A scratch records one `TaskScratched` instead.

        Raises
        ------
        SelectionError, RepeatError
            As `lists` raises them.
        """
        return [*self._assignments, *self._closes]

    @property
    def _closes(self) -> list['Event']:
        """One event per completion, deepest first."""
        return [completion.event for completion in self._completions]

    @property
    def _assignments(self) -> list['Event']:
        """The `TaskUpdated` of each closed task given a new id."""
        return [
            task_id.assignment(self.path.stem)
            for task_id in self._lines.assigned
        ]

    @property
    def _completions(self) -> list['TaskCompletion']:
        """One per task the completion finishes, deepest first.

        The recurrence takes the fields it gains. The attributes go to
        the named task alone.
        """
        return [
            TaskCompletion(
                ancestry,
                self._lines.ids,
                self._lines.gained(ancestry.node),
                self._completed_on,
                self.path.stem,
                self._attrs if ancestry.node is self._task.node else None,
                self._scratched,
            )
            for ancestry in self._lines.ancestries
        ]


class CompletionLines:
    """The lines a close edits: stamped, checked off, or dropped.

    `source` draws each new id. `ancestry` holds the named task and every
    task above it, outermost first. `day` is the day the close is for.
    `scratched` marks a close that completes nothing.
    """

    def __init__(
        self,
        source: TodoSource,
        ancestry: list[TaskNode],
        day: date,
        scratched: bool = False,
    ) -> None:
        self._source = source
        self._ancestry = ancestry
        self._day = day
        self._scratched = scratched

    @property
    def stamps(self) -> dict[int, dict[str, str]]:
        """The fields each line gains, by its index.

        A task still in the list gains the id of its stream. The
        recurrence gains its own fields as well.

        Raises
        ------
        RepeatError
            As `gained` raises it.
        """
        return {
            ancestry.node.raw_index: {
                **self.gained(ancestry.node),
                'ID': self.ids[ancestry.node.raw_index],
            }
            for ancestry in self._kept
        }

    def gained(self, node: TaskNode) -> dict[str, str]:
        """The fields that `node` gains: none unless the close reschedules it.

        Its next due date, and on a top-level task the day as its
        `[ADDED:]`, so its age counts from the last completion.

        Parameters
        ----------
        node : TaskNode
            A task that the close finishes.

        Returns
        -------
        dict[str, str]
            Each value, by the name of its field.

        Raises
        ------
        RepeatError
            Its `[REPEAT:]` does not read, or its next date passes the
            year 9999.
        """
        if node is not self._recurrence:
            return {}
        due = next_due(node.fields['REPEAT'], self._day)
        fields = {'DUE': due.isoformat()}
        if self.root_done:
            fields['ADDED'] = self._day.isoformat()
        return fields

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
        if self._scratched:
            return self._ancestry[-1].block
        if self._recurrence is not None:
            return set().union(
                *(child.block for child in self._recurrence.children)
            )
        if self.root_done:
            return self._ancestry[0].block
        return set()

    @property
    def _recurrence(self) -> TaskNode | None:
        """The task the close reschedules, or None.

        The last task the close finishes, where it repeats. A scratch
        reschedules nothing.
        """
        if self._scratched or not self.ancestries[-1].node.repeat:
            return None
        return self.ancestries[-1].node

    @property
    def root_done(self) -> bool:
        """Whether the close finishes the top-level task."""
        return not self.ancestries[-1].nested

    @property
    def assigned(self) -> list[TaskId]:
        """Each new id that a line of the list takes, deepest first.

        A block that goes keeps no line to carry an id, so it takes none.

        Raises
        ------
        RepeatError
            As `stamps` raises it.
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
            ancestry.node.raw_index: TaskId(self._source, ancestry.node)
            for ancestry in self.ancestries
        }

    @property
    def ancestries(self) -> list[Ancestry]:
        """The ancestry of the task and of each ancestor it finishes.

        Deepest first, which is the order the closes are logged. A
        scratch finishes no ancestor, and a repeating task stays open,
        so it finishes no ancestor either.
        """
        return [
            Ancestry(self._ancestry[:size])
            for size in range(len(self._ancestry), self._still_open, -1)
        ]

    @property
    def _still_open(self) -> int:
        """How many tasks at the top of the ancestry the close leaves open."""
        if self._scratched:
            return len(self._ancestry) - 1
        return max(self._stops, default=-1) + 1

    @property
    def _stops(self) -> list[int]:
        """The depth of each parent that its child's close leaves open."""
        return [
            depth
            for depth, (parent, child) in enumerate(pairwise(self._ancestry))
                if child.repeat
                or not all(c.done or c is child for c in parent.children)
        ]  # fmt: skip


class TaskCompletion:
    """One task a completion finishes, as its `TaskCompleted` records it.

    `ids` holds the id of each task the close finishes, by its line. The
    id of the task names its stream, also where the task had no `[ID:]`.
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
        ids: dict[int, str],
        recurrence_fields: dict[str, str],
        day: date,
        list_name: str,
        attrs: dict[str, str] | None = None,
        scratched: bool = False,
    ) -> None:
        self._ancestry = ancestry
        self._ids = ids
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
            self._own_id,
            self._recorded,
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
    def _own_id(self) -> str:
        """The id of the task, which names its stream."""
        return self._ids[self._ancestry.node.raw_index]

    @property
    def _recorded(self) -> TaskNode:
        """The task as it was, each subtask with the id the close gives it.

        The line of the subtask can go with the close. A reopen then finds
        it by its id in this record.
        """
        return self._ancestry.node.with_subtask_ids(self._ids)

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
        return self._ancestry.node.field_delta(self._recurrence_fields)
