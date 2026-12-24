"""Lay a selection out as aligned text tables, or as JSON.

The text form is plain aligned text, not markdown: a markdown table
states no column widths, so it prints ragged in a terminal. Widths come
from the content, once for the whole view, so the columns line up down
the page and not merely within one category.

Terminal width is read here rather than at the CLI boundary, because
the width is an input to the layout. The probe reads COLUMNS first, so
a caller that needs a fixed width pins it in the environment.

A row is built by the selection. `_RowView` lays it out as a table
line, and the machine-readable form (README.md, "Machine-readable
output") reads the same row, so the two never derive a task apart.
"""

from functools import cached_property
from json import dumps
from shutil import get_terminal_size

from ..view import Category, Row, Selection
from .table import ElasticColumn, Page, PageSection

RANK_PLACES = 2
_COLUMNS = ('RANK', 'P', 'LOE', 'TASK', 'DUE')
_ALIGN = ('>', '>', '>', '<', '<')
_TASK_COLUMN = _COLUMNS.index('TASK')
# A title clipped below this width identifies nothing, so on a very narrow
# terminal the line overruns and wraps.
_MIN_TASK_WIDTH = 20


class View:
    """A selection rendered for a terminal: a header, then a table each."""

    def __init__(self, selection: Selection) -> None:
        self._selection = selection

    @cached_property
    def text(self) -> str:
        """The page, and `no items` under it where no list has one open."""
        return f'{self._page.text}{self._note}'

    @property
    def _page(self) -> Page:
        return Page(
            self._header,
            _COLUMNS,
            _ALIGN,
            self._sections,
            self._task_column,
        )

    @property
    def _note(self) -> str:
        """`no items`, where no list has an open top-level item."""
        return '\n\nno items' if self._selection.empty else ''

    @property
    def _header(self) -> str:
        if not self._selection.active:
            return self._stamp
        return f'{self._stamp} — active: {self._active}'

    @property
    def _sections(self) -> list[PageSection]:
        return [
            _CategoryView(category).section
            for category in self._selection.categories
        ]

    @property
    def _task_column(self) -> ElasticColumn:
        return ElasticColumn(_TASK_COLUMN, _MIN_TASK_WIDTH, self._columns)

    @property
    def _stamp(self) -> str:
        """The day of the week, the date, and the time of the view."""
        return f'{self._selection.now:%A %Y-%m-%d %H:%M}'

    @property
    def _active(self) -> str:
        """The active categories on one line, in a settled order."""
        return ', '.join(sorted(self._selection.active))

    @cached_property
    def _columns(self) -> int:
        """The width to lay out in: the terminal's, or 80 if it has none."""
        return get_terminal_size().columns


class _CategoryView:
    """One category of a selection laid out as a section of the page."""

    def __init__(self, category: Category) -> None:
        self._category = category

    @property
    def section(self) -> PageSection:
        return PageSection(
            self._category.name, self._rows, self._category.hidden
        )

    @property
    def _rows(self) -> list[tuple[str, ...]]:
        """The cells of each row the category shows."""
        return [_RowView(row).cells for row in self._category.shown]


class _RowView:
    """One row of a selection laid out as the cells of a table line.

    `_RowJsonView` publishes the same row's stored fields verbatim. This
    view labels the earliest due date, and marks the open children and a
    date that a subtask holds.
    """

    def __init__(self, row: Row) -> None:
        self._row = row

    @property
    def cells(self) -> tuple[str, ...]:
        """The five values a table shows, in the order its columns run."""
        return (
            f'{self._row.rank:.1f}',
            f'{self._row.priority:.1f}',
            self._loe,
            f'{self._row.task.title}{self._badge}',
            f'{self._due_label}{self._due_mark}',
        )

    @property
    def _loe(self) -> str:
        """The level of effort, or nothing where there is no estimate."""
        if self._row.task.loe is None:
            return ''
        return str(self._row.task.loe)

    @property
    def _badge(self) -> str:
        """The outstanding-children mark, if the task has any.

        `(+2)`, not `(2 subtasks)`: it stays out of the title's way, and
        the count needs no plural.
        """
        return f' (+{self._row.subtasks})' if self._row.subtasks else ''

    @property
    def _due_label(self) -> str:
        """How the earliest due date reads in a table: a label, or the date.

        Named apart from the stored `due` field, which `_RowJsonView`
        publishes verbatim.
        """
        if self._row.task.earliest_due is None:
            return ''
        if self._row.parsed_due is None:
            # A due value that does not parse as a date, such as the
            # placeholder `YYYY-MM-DD`, shows as written.
            return self._row.task.earliest_due
        if self._row.parsed_due < self._row.today:
            return 'OVERDUE'
        if self._row.parsed_due == self._row.today:
            return 'TODAY'
        return self._row.task.earliest_due

    @property
    def _due_mark(self) -> str:
        """` (+)` where the due date is that of an open subtask.

        `update --due` on the task does not move such a date.
        """
        if self._row.task.earliest_due == self._row.task.due:
            return ''
        return ' (+)'


class SelectionJsonView:
    """A selection laid out as JSON, for an agent to read."""

    def __init__(self, selection: Selection) -> None:
        self._selection = selection

    @property
    def json(self) -> str:
        """`_data` as a JSON document, indented for a person to read too.

        The schema is a contract for agents; see `_data` for its shape.
        """
        return dumps(self._data, indent=2)

    @property
    def _data(self) -> dict[str, object]:
        """The machine-readable form of the selection.

        Shaped as::

            {"date": "2026-08-05",
             "active": ["career", "events", "study", "work"],
             "categories": [{"name": "work", "hidden": 2, "tasks": [
                 {"list": "work", "id": null, "title": "...", "rank": 6.0,
                  "priority": 2.0, "loe": null, "due": null,
                  "earliest_due": null, "added": "2026-05-10",
                  "repeat": null,
                  "tags": [], "subtasks": 0}]}]}
        """
        return {
            'date': self._selection.today.isoformat(),
            'active': sorted(self._selection.active),
            'categories': [category.data for category in self._categories],
        }

    @property
    def _categories(self) -> list['_CategoryJsonView']:
        """The selection's categories, each laid out as JSON."""
        return [
            _CategoryJsonView(category)
            for category in self._selection.categories
        ]


class _CategoryJsonView:
    """One category of a selection laid out as JSON."""

    def __init__(self, category: Category) -> None:
        self._category = category

    @property
    def data(self) -> dict[str, object]:
        """The category as `SelectionJsonView._data` records it.

        `hidden` is how many of the category's open items the view
        leaves out. Without it an abridged document reads exactly like
        a complete one, and a reader has no way of knowing to ask for
        the rest.
        """
        return {
            'name': self._category.name,
            'hidden': self._category.hidden,
            'tasks': [row.data for row in self._rows],
        }

    @property
    def _rows(self) -> list['_RowJsonView']:
        """The rows the category shows, each laid out as JSON."""
        return [
            _RowJsonView(row, self._category.name)
            for row in self._category.shown
        ]


class _RowJsonView:
    """One task of a selection laid out as JSON.

    `list_name` is the name of the category that shows the row.
    """

    def __init__(self, row: Row, list_name: str) -> None:
        self._row = row
        self._list_name = list_name

    @property
    def data(self) -> dict[str, object]:
        """The task as `_CategoryJsonView.data` records it.

        Stored fields are carried verbatim -- no OVERDUE/TODAY labels.
        `earliest_due` is the date that the table shows and ranks by.
        `rank` is rounded for display and must not be used to re-sort;
        the array order is the rank order.
        """
        return {
            'list': self._list_name,
            'id': self._row.task.task_id,
            'title': self._row.task.title,
            'rank': round(self._row.rank, RANK_PLACES),
            'priority': self._row.priority,
            'loe': self._row.task.loe,
            'due': self._row.task.due,
            'earliest_due': self._row.task.earliest_due,
            'added': self._row.task.added,
            'repeat': self._row.task.repeat,
            'tags': self._row.task.tags,
            'subtasks': self._row.subtasks,
        }
