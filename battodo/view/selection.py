"""Decide what a view shows: which lists, which tasks, in what order.

Layout has no say in what is chosen: the presenters of a selection read
this module, and never the other way about.

A view holds every open top-level item. A due date far ahead lowers an
item's rank instead of hiding it (ADR 0026).

Items sort by the rank computed in `rank.py` (ADR 0005) rather than by
stored priority, which is what lets the table show a rank at all: the
file states no order of its own.
"""

from datetime import date, datetime
from functools import cached_property
from itertools import repeat

from batconf import Configuration

from ..lists import (
    TodoList,
    TodoSource,
    full_view,
    item_count,
)
from ..parser import OPEN_HEADING, TaskNode, parse_date
from ..rank import DEFAULT_DUE_CURVE, Curve, multiplier, parse_curve, rank
from ..refusal import RefusalError
from .schedule import Schedule


class SourceError(RefusalError):
    """The configured source directory yields no todo lists.

    Raised rather than rendering an empty view, which reads as
    "nothing to do" instead of "I looked in the wrong place". The
    message always carries the resolved path. A new source, with an
    empty history, is no error.
    """


NO_DUE_SORTS_LAST = 'zzzz'
# A view shows this many items of a category before it starts abridging.
TOP_N = 5


class Selection:
    """What one view shows, for one source read at one moment."""

    def __init__(
        self,
        source: TodoSource,
        now: datetime,
        *,
        show_all: bool,
        top_n: int = TOP_N,
        rank_due_curve: str = DEFAULT_DUE_CURVE,
        windows: str = '',
        always_active: str = '',
    ) -> None:
        self._source = source
        self.now = now
        self._show_all = show_all
        self._top_n = top_n
        self._raw_curve = rank_due_curve
        self._raw_windows = windows
        self._raw_always_active = always_active

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        show_all: bool,
    ) -> 'Selection':
        """Build a selection from a resolved configuration.

        Every configuration value is a string, so the item count is
        decoded by `item_count`, and `view.all` by `full_view`.
        `show_all` shows every item whatever `view.all` holds. The
        due-date curve and the schedule stay text until a read decodes
        them.

        Raises
        ------
        RefusalError
            The configured count is not a whole number of one or more,
            or `view.all` is not true or false.
        """
        return cls(
            TodoSource.from_config(conf),
            now,
            # The decode runs before the flag, so --all never hides a
            # bad view.all.
            show_all=full_view(conf.view.all) or show_all,
            top_n=item_count(conf.view.top),
            rank_due_curve=conf.view.rank_due_curve,
            # The lookup reads an empty value as absent, so each read
            # supplies the empty default itself.
            windows=getattr(conf.view, 'windows', ''),
            always_active=getattr(conf.view, 'always_active', ''),
        )

    @property
    def today(self) -> date:
        return self.now.date()

    @property
    def _limit(self) -> int | None:
        """How many items a category may show; None for all of them."""
        return None if self._show_all else self._top_n

    @property
    def active(self) -> set[str]:
        """The categories open at `now`."""
        return self._schedule.active

    @cached_property
    def _schedule(self) -> Schedule:
        """The schedule of the categories, read at `now`."""
        return Schedule(
            self.now,
            windows=self._raw_windows,
            always_active=self._raw_always_active,
        )

    @cached_property
    def _lists(self) -> list[TodoList]:
        """Every list in the source, in display order.

        Raises
        ------
        SourceError
            The source holds no todo lists, and its history is not
            empty.
        """
        if not self._resolved.lists and not self._resolved.unused:
            raise SourceError(
                f'no todo lists (no file with a "{OPEN_HEADING}" heading) '
                f'in: {self._resolved.path}',
                field='source_dir',
            )
        return sorted(self._resolved.lists, key=lambda todo: todo.order)

    @cached_property
    def _resolved(self) -> TodoSource:
        """The source at its resolved path, which a view reads and names."""
        return TodoSource(self._source.path.resolve())

    @cached_property
    def _curve(self) -> Curve:
        """The due-date curve every task of the view is ranked on.

        Raises
        ------
        RefusalError
            The configured curve does not decode.
        """
        return parse_curve(self._raw_curve)

    def _shows(self, todo: TodoList) -> bool:
        """Whether `todo` has any place in this view.

        A category with windows is shown while it is active, or whenever
        everything has been asked for -- a shut window is the view being
        selective, and asking for all of it says not to be. A category
        with no window has no window to be outside of.

        Opting out is not a window, and nothing reopens it: a parked
        list stays out of every view.
        """
        shut = self._schedule.shuts(todo.name)
        if shut and not self._show_all:
            return False
        return not todo.parked

    @cached_property
    def categories(self) -> list['Category']:
        """The categories a view renders, each with its rows."""
        return [
            category
            for category in self.every_category
                if self._shows(category.todo) and category.rows
        ]  # fmt: skip

    @property
    def empty(self) -> bool:
        """Whether no list has an open top-level item.

        A list that the view does not show counts too.
        """
        return not any(category.rows for category in self.every_category)

    @cached_property
    def every_category(self) -> list['Category']:
        """A category per list, in display order, shown or not.

        A curve that does not decode is refused even where the source
        holds no list. A refusal of the lists comes first.
        """
        return [
            Category(todo, self.today, curve, self._limit)
            for todo, curve in zip(self._lists, repeat(self._curve))
        ]


class Category:
    """One list's place in a view: what it shows, and what it holds back.

    The open tasks of `todo` rank on the day and the curve of the view.
    """

    def __init__(
        self,
        todo: TodoList,
        today: date,
        curve: Curve,
        limit: int | None,
    ) -> None:
        self.todo = todo
        self._today = today
        self._curve = curve
        self._limit = limit

    @property
    def name(self) -> str:
        """The name of the list."""
        return self.todo.name

    @cached_property
    def rows(self) -> list['Row']:
        """A row per open task, in the order a view shows them."""
        return sorted(self._open_rows, key=lambda row: row.key)

    @property
    def _open_rows(self) -> list['Row']:
        """A row per open top-level task."""
        return [
            Row(task, self._today, self._curve)
            for task in self.todo.document.tasks
                if not task.done
        ]  # fmt: skip

    @property
    def shown(self) -> list['Row']:
        """The rows that make it into the view."""
        # A slice up to None holds every row, as the first branch does.
        # pragma: no mutate block
        return self.rows if self._limit is None else self.rows[: self._limit]

    @property
    def hidden(self) -> int:
        """How many rows the limit held back."""
        return len(self.rows) - len(self.shown)


class Row:
    """One task as a view carries it: its rank, priority and children.

    The text form and the JSON form of a view both read the task from
    these values.
    """

    def __init__(self, task: TaskNode, today: date, curve: Curve) -> None:
        self.task = task
        self._today = today
        self._curve = curve

    @cached_property
    def key(self) -> tuple[float, str, str]:
        """Rank descending, then nearest due, undated last, then title."""
        return (
            -self.rank,
            self.task.earliest_due or NO_DUE_SORTS_LAST,
            self.task.title,
        )

    @cached_property
    def rank(self) -> float:
        """The task's rank on the day and the curve of the view."""
        return rank(self.task, self._today, self._curve)

    @cached_property
    def priority(self) -> float:
        """The task's stored priority, as a multiplier."""
        return multiplier(self.task)

    @cached_property
    def subtasks(self) -> int:
        """How many of the task's children are still open."""
        return len(self._open_children)

    @cached_property
    def _open_children(self) -> list[TaskNode]:
        """The task's incomplete children."""
        return [
            child
            for child in self.task.children
                if not child.done
        ]  # fmt: skip

    @property
    def due_label(self) -> str:
        """How the earliest due date reads in a view: a label, or the date.

        Nothing for a task without one. The stored date is a field of
        `task`.
        """
        if self.task.earliest_due is None:
            return ''
        if self._parsed_due is None:
            # A due value that does not parse as a date, such as the
            # placeholder `YYYY-MM-DD`, shows as written.
            return self.task.earliest_due
        if self.overdue:
            return 'OVERDUE'
        if self._parsed_due == self._today:
            return 'TODAY'
        return self.task.earliest_due

    @cached_property
    def _parsed_due(self) -> date | None:
        """The earliest due date as a date, or None if none can be read."""
        return parse_date(self.task.earliest_due)

    @property
    def overdue(self) -> bool:
        """Whether the earliest due date is before the day of the view."""
        return self._parsed_due is not None and self._parsed_due < self._today

    @property
    def due_below(self) -> bool:
        """Whether the earliest due date is that of an open subtask.

        An edit of the due date of the task does not move such a date.
        """
        return self.task.earliest_due != self.task.due
