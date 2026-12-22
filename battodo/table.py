"""Lay rows of cells out as aligned text tables.

The view and the completed digest lay their tables out here. Each one
sizes one set of widths for all of its tables, so the columns line up
down the whole page, and joins the tables under its header with
`page_text`.
"""

from dataclasses import dataclass
from functools import cached_property

INDENT = '  '
GAP = '  '
RULE = '─'
ELLIPSIS = '…'


class Page:
    """A header, then one table per section, all at the same widths.

    One set of widths serves every table, so the columns line up down
    the whole page.
    """

    def __init__(
        self,
        header: str,
        columns: tuple[str, ...],
        align: tuple[str, ...],
        sections: list['PageSection'],
        elastic: 'ElasticColumn | None' = None,
    ) -> None:
        self._header = header
        self._columns = columns
        self._align = align
        self._sections = sections
        self._elastic = elastic

    @property
    def text(self) -> str:
        """The header, then each table under a blank line."""
        return '\n\n'.join(
            [self._header, *(table.text for table in self._tables)]
        )

    @property
    def _tables(self) -> list['Table']:
        return [
            Table(
                section.name,
                self._columns,
                self._align,
                section.rows,
                self._widths,
                section.hidden,
            )
            for section in self._sections
        ]

    @cached_property
    def _widths(self) -> list[int]:
        """Each column's width, the elastic one fitted to its line."""
        if self._elastic is None:
            return self._content_widths
        return self._elastic.fit(self._content_widths)

    @property
    def _content_widths(self) -> list[int]:
        """Each column's width: its widest cell, the name included."""
        return [
            max(len(cell) for cell in column)
            for column in zip(self._columns, *self._rows)
        ]

    @property
    def _rows(self) -> list[tuple[str, ...]]:
        """The rows of every section, in the order of the page."""
        return [
            row
            for section in self._sections
            for row in section.rows
        ]  # fmt: skip


@dataclass(frozen=True)
class PageSection:
    """One table of a page: its name, its rows, and how many it holds back."""

    name: str
    rows: list[tuple[str, ...]]
    hidden: int = 0


@dataclass(frozen=True)
class ElasticColumn:
    """The column that gives way when a line has too little room."""

    position: int
    minimum: int
    line_width: int

    def fit(self, widths: list[int]) -> list[int]:
        """`widths`, with this column cut to the room the others leave.

        The column keeps its minimum, so a narrower line overruns.
        """
        width = widths[self.position]
        room = self.line_width - (table_width(widths) - width)
        fitted = list(widths)
        fitted[self.position] = max(self.minimum, min(width, room))
        return fitted


def page_text(header: str, tables: list['Table']) -> str:
    """The header, then each table under a blank line and its heading."""
    out = [header]
    for table in tables:
        out.append('')
        out.append(table.heading)
        out.extend(table.lines)
    return '\n'.join(out)


class Table:
    """One titled table of rows, at widths a whole page shares.

    Every cell is cut to the width of its column. A column as wide as
    its widest cell cuts nothing.
    """

    def __init__(
        self,
        name: str,
        columns: tuple[str, ...],
        align: tuple[str, ...],
        rows: list[tuple[str, ...]],
        widths: list[int],
        hidden: int = 0,
    ) -> None:
        self._name = name
        self._columns = columns
        self._align = align
        self._rows = rows
        self._widths = widths
        self._hidden = hidden

    @property
    def text(self) -> str:
        """The heading, then the lines under it."""
        return '\n'.join([self.heading, *self.lines])

    @property
    def heading(self) -> str:
        """A titled rule spanning the table, e.g. `── Work ────`.

        Ruled to the table's own width, not the terminal's: a divider
        that wraps looks worse than a row that does.
        """
        prefix = f'{RULE * 2} {self._title} '
        return prefix + RULE * max(0, table_width(self._widths) - len(prefix))

    @property
    def _title(self) -> str:
        return self._name.replace('-', ' ').capitalize()

    @property
    def lines(self) -> list[str]:
        """Everything under the heading: the column names, then the rows."""
        out = [self._line(self._columns)]
        out.extend(self._line(cells) for cells in self._rows)
        if self._hidden:
            out.append(f'{INDENT}{ELLIPSIS} and {self._hidden} more')
        return out

    def _line(self, cells: tuple[str, ...]) -> str:
        """Clip, pad and align one row's cells. Trailing space is stripped."""
        laid = (
            f'{_clip(cell, size):{align}{size}}'
            for cell, align, size in zip(cells, self._align, self._widths)
        )
        return f'{INDENT}{GAP.join(laid)}'.rstrip()


def table_width(widths: list[int]) -> int:
    """How wide a table laid out to `widths` comes out."""
    return len(INDENT) + sum(widths) + len(GAP) * (len(widths) - 1)


def _clip(text: str, width: int) -> str:
    """`text` cut to `width`, the cut marked where it happened."""
    if len(text) <= width:
        return text
    return text[: width - 1] + ELLIPSIS


def column_widths(
    columns: tuple[str, ...],
    rows: list[tuple[str, ...]],
) -> list[int]:
    """Each column's width: its widest cell, the name included."""
    return [
        max(len(cell) for cell in column) for column in zip(columns, *rows)
    ]
