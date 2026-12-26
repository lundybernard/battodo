"""Lay rows of cells out as aligned text tables.

The view and the completed digest each build one `Page` here, and read
its text.
"""

from dataclasses import dataclass
from functools import cached_property

from ..shown_text import one_line

_INDENT = '  '
_GAP = '  '
_RULE = '─'
_ELLIPSIS = '…'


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
            [one_line(self._header), *(table.text for table in self._tables)]
        )

    @property
    def _tables(self) -> list['_Table']:
        return [
            _Table(section, self._columns, self._align, self._widths)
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
            for row in section.shown_rows
        ]  # fmt: skip


@dataclass(frozen=True)
class PageSection:
    """One table of a page: its name, its rows, and how many it holds back."""

    name: str
    rows: list[tuple[str, ...]]
    hidden: int = 0

    @cached_property
    def shown_rows(self) -> list[tuple[str, ...]]:
        """The rows, each cell as a terminal shows it."""
        return [tuple(one_line(cell) for cell in row) for row in self.rows]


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
        room = self.line_width - (_table_width(widths) - width)
        fitted = list(widths)
        fitted[self.position] = max(self.minimum, min(width, room))
        return fitted


class _Table:
    """One titled table of rows, at widths a whole page shares.

    Every cell is cut to the width of its column. A column as wide as
    its widest cell cuts nothing.
    """

    def __init__(
        self,
        section: PageSection,
        columns: tuple[str, ...],
        align: tuple[str, ...],
        widths: list[int],
    ) -> None:
        self._section = section
        self._columns = columns
        self._align = align
        self._widths = widths

    @property
    def text(self) -> str:
        """The heading, then the lines under it."""
        return '\n'.join([self._heading, *self._lines])

    @property
    def _heading(self) -> str:
        """A titled rule spanning the table, e.g. `── Work ────`.

        Ruled to the table's own width, not the terminal's: a divider
        that wraps looks worse than a row that does.
        """
        return f'{_RULE * 2} {self._title} '.ljust(
            _table_width(self._widths),
            _RULE,
        )

    @property
    def _lines(self) -> list[str]:
        """Everything under the heading: the column names, then the rows."""
        out = [self._line(self._columns)]
        out.extend(self._line(cells) for cells in self._section.shown_rows)
        if self._section.hidden:
            out.append(f'{_INDENT}{_ELLIPSIS} and {self._section.hidden} more')
        return out

    @property
    def _title(self) -> str:
        return one_line(self._section.name).replace('-', ' ').capitalize()

    def _line(self, cells: tuple[str, ...]) -> str:
        """Clip, pad and align one row's cells. Trailing space is stripped."""
        laid = (
            f'{_clip(cell, size):{align}{size}}'
            for cell, align, size in zip(cells, self._align, self._widths)
        )
        return f'{_INDENT}{_GAP.join(laid)}'.rstrip()


def _table_width(widths: list[int]) -> int:
    """How wide a table laid out to `widths` comes out."""
    return len(_INDENT) + sum(widths) + len(_GAP) * (len(widths) - 1)


def _clip(text: str, width: int) -> str:
    """`text` cut to `width`, the cut marked where it happened."""
    if len(text) <= width:
        return text
    return text[: width - 1] + _ELLIPSIS
