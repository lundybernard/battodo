"""The pages that the screens show. This module imports no Textual.

Each text of a page is ready for a screen: a model passes every text from
outside the program through the filter of `text.py`, and a widget filters
nothing. A key is no text of a page. It holds the raw values that name a
list or a task, and no widget shows it.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from ..parser import TaskNode
from ..view import Category, Row, Selection
from .session import Answer, Note
from .text import many_lines, one_line

_NO_TASK = 'no items'
# What starts a later line of a note: the width of its day and of the gap.
_NOTE_INDENT = '\n' + ' ' * 12


class HomePage:
    """The ranked view across the lists: one section per list.

    Parameters
    ----------
    view : Answer[Selection]
        The view of the source, or the refusal of its read.
    every_list : bool
        Whether a list that the view leaves out has a section too: a
        parked list, one outside its time window, and one with no task.
    """

    def __init__(self, view: Answer[Selection], *, every_list: bool) -> None:
        self._view = view
        self._every_list = every_list

    @property
    def banner(self) -> str:
        """The refusal, then each warning, on a line of its own."""
        return _banner(_messages(self._view))

    @property
    def heading(self) -> str:
        """The time of the view, and the lists whose window is open."""
        if self._view.value is None:
            return ''
        stamp = f'{self._view.value.now:%A %Y-%m-%d %H:%M}'
        return one_line(f'{stamp}{_active_lists(self._view.value)}')

    @property
    def note(self) -> str:
        """What stands in place of tasks where no list has an open one."""
        if self._view.value is None or not self._view.value.empty:
            return ''
        return _NO_TASK

    @property
    def lines(self) -> list['Line']:
        """The lines of each section, in display order."""
        return [
            line
            for category in self._categories
            for line in _Section(category).lines
        ]

    @property
    def _categories(self) -> list[Category]:
        """The lists that have a section."""
        if self._view.value is None:
            return []
        if self._every_list:
            return self._view.value.every_category
        return self._view.value.categories


class ListPage:
    """One list in full, parked or not.

    Parameters
    ----------
    view : Answer[Selection]
        The view of the source, or the refusal of its read.
    list_name : str
        The name of the list.
    """

    def __init__(self, view: Answer[Selection], list_name: str) -> None:
        self._view = view
        self._list_name = list_name

    @property
    def banner(self) -> str:
        """Why there is no list, then each warning, on a line of its own."""
        return _banner([*self._gone, *_messages(self._view)])

    @property
    def _gone(self) -> list[str]:
        """A message, where the source does not hold the list any more."""
        if self._view.value is None or self._section:
            return []
        return ['this list is not in the source any more']

    @property
    def heading(self) -> str:
        """The title of the list, then its name, which no other list has."""
        return f'{self._title} — {one_line(self._list_name)}'

    @property
    def _title(self) -> str:
        """The title of the list, also where the source has no such list."""
        if self._section is None:
            return _list_title(self._list_name)
        return self._section.title

    @property
    def note(self) -> str:
        """What stands in place of tasks where the list has no open one."""
        return _NO_TASK if self._section and not self.lines else ''

    @property
    def lines(self) -> list['TaskLine']:
        """A line for each open task of the list."""
        return self._section.every_task if self._section else []

    @property
    def _section(self) -> '_Section | None':
        """The list in the view, or None where the view has no such list."""
        return _Section.named(self._view, self._list_name)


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
        key: 'TaskKey',
        notes: Answer[tuple[Note, ...]],
    ) -> None:
        self._view = view
        self._key = key
        self._notes = notes

    @property
    def banner(self) -> str:
        """Why a part is missing, then each warning of both reads once."""
        reads = [*_messages(self._notes), *_messages(self._view)]
        return _banner(dict.fromkeys([*self._gone, *reads]))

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
        section = _Section.named(self._view, self._key.list_name)
        return section.row(self._key) if section else None


@dataclass(frozen=True)
class Block:
    """One titled part of a task page, on as many lines as it needs."""

    title: str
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


class _Section:
    """One list of a view, as the lines of a page."""

    def __init__(self, category: Category) -> None:
        self._category = category

    @classmethod
    def named(cls, view: Answer[Selection], name: str) -> '_Section | None':
        """The list `name` of a view, or None where the view has none."""
        if view.value is None:
            return None
        return next(
            (
                cls(category)
                for category in view.value.every_category
                    if category.name == name
            ),
            None,
        )  # fmt: skip

    @property
    def lines(self) -> list['Line']:
        """The heading, the tasks that the view shows, and the rest."""
        return [
            ListLine(self.title, self._category.name, heading=True),
            *self.every_task[: len(self._category.shown)],
            *self._rest,
        ]

    @property
    def title(self) -> str:
        """The title of the list, with a mark on a parked one."""
        return f'{_list_title(self._category.name)}{self._parked}'

    @property
    def _parked(self) -> str:
        """The mark on a parked list."""
        return ' (parked)' if self._category.todo.parked else ''

    @property
    def every_task(self) -> list['TaskLine']:
        """A line for each open task, in the order of the view."""
        return [
            TaskLine(_Cells(row).texts, key)
            for row, key in zip(self._category.rows, self._keys)
        ]

    def row(self, key: 'TaskKey') -> Row | None:
        """The open task that `key` names, or None."""
        return dict(zip(self._keys, self._category.rows)).get(key)

    @property
    def _keys(self) -> list['TaskKey']:
        """The key of each open task, in the order of the view."""
        seen: Counter[tuple[str | None, str | None]] = Counter()
        keys = []
        for row in self._category.rows:
            title = None if row.task.task_id else row.task.title
            name = (row.task.task_id, title)
            keys.append(TaskKey(self._category.name, *name, seen[name]))
            seen[name] += 1
        return keys

    @property
    def _rest(self) -> list['ListLine']:
        """The count of the tasks that the view holds back, if any."""
        if not self._category.hidden:
            return []
        text = f'… and {self._category.hidden} more'
        return [ListLine(text, self._category.name, heading=False)]


class _Cells:
    """One row of a view as the cells of a task line.

    The marks are those of `btodo view`: `(+2)` counts the open subtasks,
    and `(+)` stands beside a due date that a subtask holds.
    """

    def __init__(self, row: Row) -> None:
        self._row = row

    @property
    def texts(self) -> tuple[str, ...]:
        """The text of each cell, in the order of COLUMNS."""
        return (
            f'{self._row.rank:.1f}',
            f'{self._row.priority:.1f}',
            self._effort,
            one_line(f'{self._row.task.title}{self._subtasks}'),
            one_line(f'{self._row.due_label}{self._due_mark}'),
        )

    @property
    def _effort(self) -> str:
        """The level of effort, or nothing where the task has none."""
        return '' if self._row.task.loe is None else str(self._row.task.loe)

    @property
    def _subtasks(self) -> str:
        """The count of the open subtasks, if the task has any."""
        return f' (+{self._row.subtasks})' if self._row.subtasks else ''

    @property
    def _due_mark(self) -> str:
        """The mark on the due date of a subtask."""
        return ' (+)' if self._row.due_below else ''


@dataclass(frozen=True)
class ListLine:
    """A line that opens a list: its heading, or the count of the rest."""

    text: str
    list_name: str
    heading: bool

    @property
    def key(self) -> tuple[str, bool]:
        """What the line keeps in the next read."""
        return self.list_name, self.heading


@dataclass(frozen=True)
class TaskLine:
    """A line that opens a task: one cell for each of COLUMNS."""

    cells: tuple[str, ...]
    key: 'TaskKey'


@dataclass(frozen=True)
class TaskKey:
    """What names one open task of a list in each read.

    `title` is None for a task with an id. `place` counts the earlier
    tasks of the list that have the same id and title.
    """

    list_name: str
    task_id: str | None
    title: str | None
    place: int


Line = ListLine | TaskLine


def _list_title(name: str) -> str:
    """The name of a list as `btodo view` titles it."""
    return one_line(name.replace('-', ' ').capitalize())


def _active_lists(selection: Selection) -> str:
    """The lists whose window is open, as the heading of a view ends."""
    names = ', '.join(sorted(selection.active))
    return f' — active: {names}' if names else ''


def _messages(answer: Answer[Any]) -> list[str]:
    """The refusal of an answer, then its warnings.

    A banner cuts a long text at the end, so the refusal comes first.
    """
    refusals = [] if answer.refusal is None else [answer.refusal]
    return [*refusals, *answer.warnings]


def _banner(messages: Iterable[str]) -> str:
    """Each message on a line of its own."""
    return '\n'.join(one_line(message) for message in messages)


@dataclass(frozen=True)
class Column:
    """One column of the task lines. The one without a width gives way."""

    name: str
    width: int | None
    right: bool = False


COLUMNS = (
    Column('RANK', 6, right=True),
    Column('P', 4, right=True),
    Column('LOE', 4, right=True),
    Column('TASK', None),
    Column('DUE', 14),
)
# The space between two columns.
GAP = 2
# A title cut below this width identifies nothing, so a narrower line
# overruns instead.
_MIN_TITLE = 10


def column_widths(line_width: int) -> tuple[int, ...]:
    """The width of each of COLUMNS on a line of `line_width` cells."""
    fixed = sum(column.width or 0 for column in COLUMNS)
    room = line_width - fixed - GAP * (len(COLUMNS) - 1)
    return tuple(column.width or max(_MIN_TITLE, room) for column in COLUMNS)


def position_after(lines: Sequence[Line], line: Line, position: int) -> int:
    """Where the cursor stands in the `lines` of a new read.

    On the line with the key of `line`, or else as near to `position` as
    the lines go: -1 where there is none.
    """
    for new_position, new_line in enumerate(lines):
        if new_line.key == line.key:
            return new_position
    return min(position, len(lines) - 1)
