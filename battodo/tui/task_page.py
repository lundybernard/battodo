"""The `TaskPage` of one task.

This module imports no Textual. Each text of a page is ready for a screen, as
in `models.py`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from ..parser import TaskNode
from ..view import Row, Selection
from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
from .key_table import said
from .labels import DAY_WIDTH, HEADINGS, LABELS
from .managing import Managing
from .models import TaskKey, banner_text, messages
from .outcome import quoted
from .reopening import Reopening
from .session import Answer, Note
from .text import many_lines, one_line

_INDENT = '  '
_REOPEN = 'press {tick} to open it again'


class TaskPage:
    """One open task: its fields, its description, its subtasks, its notes.

    Parameters
    ----------
    view : Answer[Selection]
        The view of the source, or the refusal of its read.
    key : TaskKey
        The key of the task, in the list that holds it.
    notes : Answer[tuple[Note, ...]]
        The notes of the task, or the refusal of their read.
    """

    def __init__(
        self,
        view: Answer[Selection],
        key: TaskKey,
        notes: Answer[tuple[Note, ...]],
    ) -> None:
        self._view = view
        self._key = key
        self._notes = notes

    @property
    def banner(self) -> str:
        """Why a part is missing, then each warning of both reads once."""
        reads = [*messages(self._notes), *messages(self._view)]
        return banner_text(dict.fromkeys([*self._gone, *reads]))

    @property
    def is_gone(self) -> bool:
        """Whether a read succeeded and does not hold the open task."""
        return self._view.value is not None and self._row is None

    @property
    def _gone(self) -> list[str]:
        """A message, where the list does not hold the open task any more."""
        if self.is_gone:
            return ['this task is not open in the list any more']
        return []

    @property
    def heading(self) -> str:
        """The title of the task in full."""
        return one_line(self._row.task.title) if self._row else ''

    @property
    def blocks(self) -> list['Block']:
        """The fields, then the description if the task has one."""
        return [block for block in self._parts if block.entries]

    @property
    def _parts(self) -> list['Block']:
        """Both blocks of an open task."""
        if self._row is None:
            return []
        fields = _Fields(self._row, self._key.list_name)
        description = _described(self._row.task.description)
        return [
            Block(HEADINGS['fields'], fields.entries),
            Block(LABELS['description'], description),
        ]

    @property
    def outline(self) -> tuple['OutlineLine', ...]:
        """A line for each task below the task."""
        if self._row is None:
            return ()
        return _Outline(self._key.list_name, self._row.task).lines

    @property
    def notes(self) -> tuple['Entry', ...]:
        """The lines of each note, or none where the task is not open."""
        if self._row is None:
            return ()
        return tuple(
            entry for note in self._notes.value or () for entry in _dated(note)
        )

    @property
    def _row(self) -> Row | None:
        """The task in the view, or None where it is not open any more."""
        return self._key.row_in(self._view)

    def managing(self, outcome: str, today: str) -> Managing | None:
        """The form that closes the task, or None where it is not open.

        Parameters
        ----------
        outcome : str
            The name of the outcome that the form shows first.
        today : str
            The day of a close that the user does not date.
        """
        if self._row is None:
            return None
        return Managing.of_task(
            self._key.list_name, self._row.task, outcome, today
        )

    @property
    def addition(self) -> Addition | None:
        """A new subtask of the task, or None where it is not open any more."""
        if self._row is None:
            return None
        list_name = self._key.list_name
        return Addition(list_name).below(list_name, self._row.task)

    @property
    def edit(self) -> Edit | None:
        """An edit of the task, or None where it is not open any more."""
        if self._row is None:
            return None
        return Edit.of_task(self._key.list_name, self._row.task)

    @property
    def annotation(self) -> Annotation | None:
        """A new note on the task, or None where it is not open any more."""
        if self._row is None:
            return None
        return Annotation.of_task(self._key.list_name, self._row.task)


@dataclass(frozen=True)
class Block:
    """One titled part of a task page, on as many lines as it needs."""

    title: str
    entries: tuple['Entry', ...]


@dataclass(frozen=True)
class Entry:
    """One line of a block: what the program says of it, then its text.

    `mark` holds no stored text: it is the label of a field, the box of a
    subtask, the day of a note, or an indent. A widget gives it a style of
    its own. A form shows no more than one line of a text that `is_cut`.
    """

    mark: str
    text: str
    is_cut: bool = False


class _Fields:
    """The fields of one task as labelled lines."""

    def __init__(self, row: Row, list_name: str) -> None:
        self._row = row
        self._list_name = list_name

    @property
    def entries(self) -> tuple[Entry, ...]:
        """A line per field that the task has. A missing id shows as `-`."""
        return tuple(
            self._entry(label, value) for label, value in self._present
        )

    def _entry(self, label: str, value: str) -> Entry:
        """The line of one field, its label as wide as the longest one."""
        return Entry(f'{label:<{self._width}}  ', one_line(value))

    @property
    def _present(self) -> list[tuple[str, str]]:
        """The label and the value of each field that the task has."""
        return [
            (LABELS[name], str(value))
            for name, value in self._all
                if value is not None
        ]  # fmt: skip

    @property
    def _width(self) -> int:
        """The width of the longest label."""
        return max(len(label) for label, _ in self._present)

    @property
    def _all(self) -> tuple[tuple[str, str | int | None], ...]:
        """The name and the value of each field, None for a missing one."""
        task = self._row.task
        return (
            ('list_name', self._list_name),
            ('task_id', task.task_id or '-'),
            ('rank', f'{self._row.rank:.1f}'),
            ('priority', f'{self._row.priority:.1f}'),
            ('loe', task.loe),
            ('due', task.due),
            ('subtask_due', self._subtask_due),
            ('repeat', task.repeat),
            ('tags', ', '.join(task.tags) or None),
            ('added', task.added),
        )

    @property
    def _subtask_due(self) -> str | None:
        """The due date of a subtask, where the view ranks the task by it."""
        return self._row.task.earliest_due if self._row.due_below else None


@dataclass(frozen=True)
class OutlineLine:
    """The line of one task below the open one.

    `task_id` is the stored id, or None. No widget shows it. `depth` is 0 for
    a direct subtask. `closing` is the close that a tick of the line writes,
    and `edit` is the edit of the task before the user changes a text.
    `reopening` is the way back of a ticked line, or None for an open one.
    """

    task_id: str | None
    text: str
    depth: int
    is_open: bool
    closing: Closing
    edit: Edit
    reopening: Reopening | None

    @property
    def entry(self) -> Entry:
        """The box of the task behind its indent, then the text."""
        box = '[ ]' if self.is_open else '[x]'
        return Entry(f'{_INDENT * self.depth}{box} ', self.text)

    @property
    def description(self) -> str:
        """The lines of the stored description, or nothing without one."""
        return many_lines(self.edit.description)

    @property
    def refusal(self) -> str:
        """Why an open line takes no tick, as raw text, or nothing."""
        return self.closing.refusal

    @property
    def edit_refusal(self) -> str:
        """Why the line opens no form, as raw text, or nothing if it does."""
        if not self.is_open:
            return (
                f'{self._name} is ticked already: this page does not edit it'
            )
        return self.edit.refusal

    @property
    def note_refusal(self) -> str:
        """Why the line takes no note, as raw text, or nothing if it does."""
        if not self.is_open:
            return (
                f'{self._name} is ticked already: this page adds no note to it'
            )
        return self.annotation.refusal

    @property
    def annotation(self) -> Annotation:
        """A new note on the subtask of the line."""
        return Annotation(
            self.closing.list_name,
            self.closing.task_id,
            self.closing.title,
            is_subtask=True,
        )

    @property
    def manage_refusal(self) -> str:
        """Why no form closes the line, as raw text, or nothing if one does."""
        if not self.is_open:
            # The title does not pass `said`: it can hold a brace.
            return f'{self._name} is ticked already: {said(_REOPEN)}'
        return self.edit.refusal

    def managing(self, outcome: str, today: str) -> Managing:
        """The form that closes the subtask, with the outcome shown first.

        Parameters
        ----------
        outcome : str
            The name of a row of `OUTCOMES`.
        today : str
            The day of a close that the user does not date.
        """
        return Managing(
            self.edit,
            self.closing.subtasks,
            self.closing.added,
            start=outcome,
            today=today,
            outcome=outcome,
            date=today,
            above=self.closing.above,
        )

    @property
    def _name(self) -> str:
        """The title in quotes, cut to a length."""
        return quoted(self.closing.title)


class _Outline:
    """The tasks below a task, in the order in which `btodo` shows them.

    `above` holds the tasks above that task, the nearest first.
    """

    def __init__(
        self, list_name: str, task: TaskNode, above: tuple[TaskNode, ...] = ()
    ) -> None:
        self._list_name = list_name
        self._task = task
        self._above = above

    @property
    def lines(self) -> tuple[OutlineLine, ...]:
        """A line for each task, each level one step deeper."""
        return tuple(
            line
            for subtask in self._task.children
            for line in (
                self._line(subtask),
                *_Outline(self._list_name, subtask, self._tasks).lines,
            )
        )

    def _line(self, task: TaskNode) -> OutlineLine:
        """The title and the fields of a direct subtask."""
        return OutlineLine(
            task.task_id,
            f'{one_line(task.title)}{_fields(task)}',
            len(self._above),
            is_open=not task.done,
            closing=Closing.of_task(self._list_name, task, above=self._titles),
            edit=Edit.of_task(self._list_name, task, is_subtask=True),
            reopening=self._reopening(task) if task.done else None,
        )

    def _reopening(self, task: TaskNode) -> Reopening:
        """The reopen of a direct subtask."""
        ancestry = [*reversed(self._tasks), task]
        return Reopening.of_task(self._list_name, ancestry)

    @property
    def _titles(self) -> tuple[str, ...]:
        """The titles of the tasks above a direct subtask."""
        return tuple(task.title for task in self._tasks)

    @property
    def _tasks(self) -> tuple[TaskNode, ...]:
        """The tasks above a direct subtask, the nearest first."""
        return self._task, *self._above


def _fields(task: TaskNode) -> str:
    """Each field that `btodo` shows beside a subtask, if it has any."""
    fields = (
        ('LOE', task.loe),
        ('DUE', task.due),
        ('REPEAT', task.repeat),
        ('TAGS', ','.join(task.tags) or None),
    )
    return ''.join(
        one_line(f' [{name}:{value}]')
        for name, value in fields
            if value is not None
    )  # fmt: skip


def _described(description: str | None) -> tuple[Entry, ...]:
    """Each line of a description, or none where the task has none."""
    if not description:
        return ()
    lines = many_lines(description).split('\n')
    return tuple(Entry(_INDENT, line) for line in lines)


def _dated(note: Note) -> tuple[Entry, ...]:
    """The first line of a note beside its day, and each later one below."""
    first, *later = many_lines(note.text).split('\n')
    below = (Entry(' ' * DAY_WIDTH, line) for line in later)
    return Entry(f'{note.day!s:<{DAY_WIDTH}}', first), *below


def cursor_position(
    lines: Sequence[OutlineLine],
    before: Sequence[OutlineLine],
    position: int,
) -> int:
    """Where the cursor stands in the `lines` of a new read.

    Parameters
    ----------
    lines : Sequence[OutlineLine]
        The outline of the new read.
    before : Sequence[OutlineLine]
        The outline of the last read. It is empty at the start.
    position : int
        Where the cursor stands in `before`.

    Returns
    -------
    int
        At the start, the first open line, or else the first one. After
        that, the line with the id under the cursor. If that line is gone,
        the nearest one that is left: the next one, or else the one before,
        and -1 where no line is left. A line without an id keeps its
        position.
    """
    if not before:
        opens = (place for place, line in enumerate(lines) if line.is_open)
        return next(opens, 0)
    for line in (*before[position:], *reversed(before[:position])):
        if line.task_id is None:
            break
        for place, new_line in enumerate(lines):
            if new_line.task_id == line.task_id:
                return place
    return min(position, len(lines) - 1)
