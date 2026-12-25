"""The page of one task. This module imports no Textual.

Each text of the page is ready for a screen, as in `models.py`.
"""

from dataclasses import dataclass

from ..parser import TaskNode
from ..view import Row, Selection
from .models import Section, TaskKey, banner_text, messages
from .session import Answer, Note
from .text import many_lines, one_line

# What starts a later line of a note: the width of its day and of the gap.
_NOTE_INDENT = '\n' + ' ' * 12


class TaskPage:
    """One open task: its fields, its description, its subtasks, its notes.

    Parameters
    ----------
    view : Answer[Selection]
        The view of the source, or the refusal of its read.
    key : TaskKey
        The key of the task, from the line that opens it.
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
    def _gone(self) -> list[str]:
        """A message, where the list does not hold the open task any more."""
        if self._view.value is None or self._row:
            return []
        return ['this task is not open in the list any more']

    @property
    def heading(self) -> str:
        """The title of the task in full."""
        return one_line(self._row.task.title) if self._row else ''

    @property
    def blocks(self) -> list['Block']:
        """Each part of the task that holds something."""
        return [block for block in self._parts if block.text]

    @property
    def _parts(self) -> list['Block']:
        """Every part of an open task."""
        if self._row is None:
            return []
        return [
            Block('Fields', _Fields(self._row, self._key.list_name).text),
            Block('Description', many_lines(self._row.task.description or '')),
            Block('Subtasks', _Outline(self._row.task).text),
            Block('Notes', self._dated_notes),
        ]

    @property
    def _dated_notes(self) -> str:
        """Each note beside its day, its later lines below its first."""
        return '\n'.join(
            f'{note.day}  {many_lines(note.text)}'.replace('\n', _NOTE_INDENT)
            for note in self._notes.value or ()
        )

    @property
    def _row(self) -> Row | None:
        """The task in the view, or None where it is not open any more."""
        section = Section.named(self._view, self._key.list_name)
        return section.row(self._key) if section else None


@dataclass(frozen=True)
class Block:
    """One titled part of a task page, on as many lines as it needs."""

    title: str
    text: str

    @property
    def entries(self) -> tuple['Entry', ...]:
        """The lines of the part."""
        raise NotImplementedError


@dataclass(frozen=True)
class Entry:
    """One line of a block: what the program says of it, then its text.

    `mark` holds no stored text: it is the label of a field, the box of a
    subtask, the day of a note, or an indent. A widget gives it a style of
    its own.
    """

    mark: str
    text: str


class _Fields:
    """The fields of one task as labelled lines."""

    def __init__(self, row: Row, list_name: str) -> None:
        self._row = row
        self._list_name = list_name

    @property
    def text(self) -> str:
        """A line per field that the task has. A missing id shows as `-`."""
        return '\n'.join(
            one_line(f'{label:<{self._width}}  {value}')
            for label, value in self._present
        )

    @property
    def _width(self) -> int:
        """The width of the longest label."""
        return max(len(label) for label, _ in self._present)

    @property
    def _present(self) -> list[tuple[str, str]]:
        """The label and the value of each field that the task has."""
        return [
            (label, str(value))
            for label, value in self._all
                if value is not None
        ]  # fmt: skip

    @property
    def _all(self) -> tuple[tuple[str, str | int | None], ...]:
        """The label and the value of each field, None for a missing one."""
        task = self._row.task
        return (
            ('List', self._list_name),
            ('ID', task.task_id or '-'),
            ('Rank', f'{self._row.rank:.1f}'),
            ('Priority', f'{self._row.priority:.1f}'),
            ('Effort', task.loe),
            ('Due', task.due),
            ('Subtask due', self._subtask_due),
            ('Repeat', task.repeat),
            ('Tags', ', '.join(task.tags) or None),
            ('Added', task.added),
        )

    @property
    def _subtask_due(self) -> str | None:
        """The due date of a subtask, where the view ranks the task by it."""
        return self._row.task.earliest_due if self._row.due_below else None


class _Outline:
    """The tasks below a task, as `btodo` shows them, without their ids."""

    def __init__(self, task: TaskNode) -> None:
        self._task = task

    @property
    def text(self) -> str:
        """A line for each task, each level one indent deeper."""
        return '\n'.join(self._lines)

    @property
    def _lines(self) -> list[str]:
        """The line of each subtask, and those of the tasks below it."""
        return [
            line
            for subtask in self._task.children
            for line in (
                f'{_checkbox(subtask)}{_marks(subtask)}',
                *(f'  {below}' for below in _Outline(subtask)._lines),
            )
        ]


def _checkbox(task: TaskNode) -> str:
    """The box and the title of a subtask."""
    return one_line(f'[{"x" if task.done else " "}] {task.title}')


def _marks(task: TaskNode) -> str:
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
