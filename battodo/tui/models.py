"""The home page and the page of a list. This module imports no Textual.

Each text of a page is ready for a screen: a model passes every text from
outside the program through the filter of `text.py`, and a widget filters
nothing. A key is no text of a page. It holds the raw values that name a
list or a task, and no widget shows it.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..view import Category, Row, Selection
from .key_table import said
from .labels import HEADINGS
from .session import Answer
from .text import one_line, shortened

_NO_TASK = 'no items'
# The most characters of a notice, and of a message on the history page.
_NOTICE_LIMIT = 500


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
        return banner_text(messages(self._view))

    @property
    def heading(self) -> str:
        """The time of the view, and the lists whose window is open."""
        if self._view.value is None:
            return ''
        return one_line(
            f'{self._view.value.now:%A %Y-%m-%d %H:%M}'
            f'{_active_lists(self._view.value)}'
        )

    @property
    def note(self) -> str:
        """The next step of the user, where no list has an open task."""
        if self._view.value is None or not self._view.value.empty:
            return ''
        if not self._view.value.every_category:
            return said(HEADINGS['no_list'])
        # The key that shows every list also hides them again.
        row = 'no_open_task_shown' if self._every_list else 'no_open_task'
        return said(HEADINGS[row])

    @property
    def lines(self) -> list['Line']:
        """The lines of each section, in display order."""
        return [
            line
            for category in self._categories
            for line in Section(category).lines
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
        return banner_text([*self._gone, *messages(self._view)])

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
    def _section(self) -> 'Section | None':
        """The list in the view, or None where the view has no such list."""
        return Section.named(self._view, self._list_name)


class Section:
    """One list of a view, as the lines of a page."""

    def __init__(self, category: Category) -> None:
        self._category = category

    @classmethod
    def named(cls, view: Answer[Selection], name: str) -> 'Section | None':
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
            TaskLine(_cells(row), _tones(row), key)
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
    """A line that opens a task: a cell and its tone for each of COLUMNS."""

    cells: tuple[str, ...]
    tones: tuple[str, ...]
    key: 'TaskKey'

    @property
    def list_name(self) -> str:
        """The name of the list that holds the task."""
        return self.key.list_name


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

    def found_in(self, view: Answer[Selection]) -> 'TaskKey':
        """The key in the list that holds the open task: its own list first.

        Only an id names the task in another list, because two tasks can have
        the same title. If no list holds the task, the key stays as it is.
        """
        if view.value is None or not self.task_id:
            return self
        lists = view.value.every_category
        keys = (self, *(replace(self, list_name=each.name) for each in lists))
        return next(
            (
                key
                for key in keys
                    if key.row_in(view)
            ),
            self,
        )  # fmt: skip

    def row_in(self, view: Answer[Selection]) -> Row | None:
        """The open task in the list of the key, or None."""
        section = Section.named(view, self.list_name)
        return section.row(self) if section else None


Line = ListLine | TaskLine


def _cells(row: Row) -> tuple[str, ...]:
    """The text of each of COLUMNS for one task, through the filter."""
    return tuple(one_line(column.cell(row)) for column in COLUMNS)


def _tones(row: Row) -> tuple[str, ...]:
    """The tone of each of COLUMNS for one task."""
    return tuple(column.tone(row) for column in COLUMNS)


def _list_title(name: str) -> str:
    """The name of a list as `btodo view` titles it."""
    return one_line(name.replace('-', ' ').capitalize())


def _active_lists(selection: Selection) -> str:
    """The lists whose window is open, as the heading of a view ends."""
    names = ', '.join(sorted(selection.active))
    return f' — active: {names}' if names else ''


def messages(answer: Answer[Any]) -> list[str]:
    """The refusal of an answer, then its warnings.

    A banner cuts a long text at the end, so the refusal comes first.
    """
    refusals = [] if answer.refusal is None else [answer.refusal]
    return [*refusals, *answer.warnings]


def banner_text(texts: Iterable[str]) -> str:
    """Each text on a line of its own."""
    return '\n'.join(one_line(text) for text in texts)


def with_notices(notices: Iterable[str], banner: str) -> str:
    """Each notice of a write, cut to a length, above the banner of a page."""
    above = short_banner_text(notices)
    return '\n'.join(text for text in (above, banner) if text)


def short_banner_text(texts: Iterable[str]) -> str:
    """Each text, cut to a length, on a line of its own."""
    return banner_text(shortened(text, _NOTICE_LIMIT) for text in texts)


@dataclass(frozen=True)
class Column:
    """One column of the task lines. The one without a width gives way.

    `cell` reads the raw text of the column from the row of a task. `tone`
    reads the name of the style of that text, or '' for the plain one.
    """

    name: str
    width: int | None
    cell: Callable[[Row], str]
    right: bool = False
    tone: Callable[[Row], str] = lambda row: ''


def _effort(row: Row) -> str:
    """The level of effort, or nothing where the task has none."""
    return '' if row.task.loe is None else str(row.task.loe)


def _title(row: Row) -> str:
    """The title, and the count of the open subtasks as `btodo view` marks it."""
    count = f' (+{row.subtasks})' if row.subtasks else ''
    return f'{row.task.title}{count}'


def _due(row: Row) -> str:
    """The due date, with the mark of `btodo view` where a subtask holds it."""
    mark = ' (+)' if row.due_below else ''
    return f'{row.due_label}{mark}'


COLUMNS = (
    Column('RANK', 6, lambda row: f'{row.rank:.1f}', right=True),
    Column('P', 4, lambda row: f'{row.priority:.1f}', right=True),
    Column('LOE', 4, _effort, right=True),
    Column('TASK', None, _title),
    Column('DUE', 14, _due, tone=lambda row: 'late' if row.overdue else ''),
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


def position_of_task(
    lines: Sequence[Line], task_id: str, position: int | None
) -> int | None:
    """Where the line of a task stands, or `position` where none shows it."""
    for new_position, line in enumerate(lines):
        if isinstance(line, TaskLine) and line.key.task_id == task_id:
            return new_position
    return position
