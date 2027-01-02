"""The lines of a page: a widget module, which imports Textual.

A widget takes text as `Content`, which reads no markup. A page has passed
each text through the filter.
"""

from collections.abc import Iterable, Sequence
from itertools import zip_longest
from typing import ClassVar

from textual.binding import Binding, BindingType
from textual.content import Content
from textual.css.styles import RulesMap
from textual.message import Message
from textual.strip import Strip
from textual.style import Style
from textual.visual import RenderOptions, Visual
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from .fresh_screen import bound
from .key_table import TABLE
from .models import (
    COLUMNS,
    GAP,
    Line,
    ListLine,
    column_widths,
    position_after,
    position_of_task,
)
from .page_screen import TONES, keep_target


class LineList(OptionList):
    """The lines of a page, with a cursor on one of them."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('down', 'cursor_down'),
        bound('up', 'cursor_up'),
        bound('first', 'first'),
        bound('last', 'last'),
        bound('page_down', 'page_down'),
        bound('page_up', 'page_up'),
        bound('update', 'update'),
        bound('open', 'select'),
        # Textual binds `right` to a scroll. As a key of `bound`, it would
        # move the line of `open` to the start of the help.
        Binding(','.join(TABLE['open'].fixed), 'select'),
    ]

    class Opened(Message):
        """The user opens the line under the cursor, or there is none.

        The list can show other lines before the screen gets the message, so
        it holds the line of the key or the click. `updates` says whether the
        key is the one that updates a task.
        """

        def __init__(
            self, line: Line | None, *, updates: bool = False
        ) -> None:
            super().__init__()
            self.line = line
            self.updates = updates

    def action_select(self) -> None:
        """Give the screen the line under the cursor. A click does it too."""
        self.post_message(self.Opened(self.line))

    def action_update(self) -> None:
        """Give the screen the line, for an update of its task."""
        self.post_message(self.Opened(self.line, updates=True))

    def show(self, lines: Sequence[Line]) -> None:
        """Show `lines`, and keep the cursor on its line."""
        position = self._position_in(lines)
        self.set_options(LineOption(line) for line in lines)
        self.highlighted = position
        self.reveal()

    def reveal(self) -> None:
        """Scroll to the cursor, after a line above has changed the height."""
        self.call_after_refresh(self.scroll_to_highlight)

    def on_resize(self) -> None:
        """Keep the cursor on the screen: a scroll can run before a layout."""
        self.reveal()

    def watch_scroll_y(self, old_value: float, new_value: float) -> None:
        """Keep the target of the scroll with the view."""
        super().watch_scroll_y(old_value, new_value)
        keep_target(self)

    def _position_in(self, lines: Sequence[Line]) -> int:
        """Where the cursor stands in `lines`: on the first one at the start."""
        if self.line is None:
            return 0
        return position_after(lines, self.line, self.highlighted or 0)

    @property
    def line(self) -> Line | None:
        """The line under the cursor, or None without one."""
        option = self.highlighted_option
        return option.line if isinstance(option, LineOption) else None

    def point(self, task_id: str) -> None:
        """Put the cursor on the line of a task, if a line shows it."""
        self.highlighted = position_of_task(
            self._all_lines, task_id, self.highlighted
        )

    @property
    def _all_lines(self) -> list[Line]:
        """The line of each option, from the top down."""
        return [
            option.line
            for option in self.options
                if isinstance(option, LineOption)
        ]  # fmt: skip


class LineOption(Option):
    """One option of a `LineList`, with the line that it shows."""

    def __init__(self, line: Line) -> None:
        super().__init__(_line_visual(line))
        self.line = line


def _line_visual(line: Line) -> Visual:
    """The line as an option of a `LineList`, a heading in bold."""
    if isinstance(line, ListLine):
        tone = 'heading' if line.heading else 'rest'
        return Content.styled(line.text, TONES[tone])
    return CellRow(line.cells, line.tones)


class CellRow(Visual):
    """One cell for each of COLUMNS, on one line of the width it gets.

    Each of `tones` is a name in TONES, or '' for a cell in the plain style.
    A row without `tones` is plain.
    """

    def __init__(
        self, cells: Iterable[str], tones: Iterable[str] = ()
    ) -> None:
        self._raw_cells = tuple(cells)
        self._tones = tuple(tones)

    def render_strips(
        self,
        width: int,
        height: int | None,
        style: Style,
        options: RenderOptions,
    ) -> list[Strip]:
        """The line, each cell cut or padded to the width of its column."""
        content = self._content(width)
        return content.render_strips(width, height, style, options)

    def _content(self, width: int) -> Content:
        """The cells side by side on a line of `width` cells."""
        cells = [
            cell.right(size, ellipsis=True)
            if column.right
            else cell.truncate(size, ellipsis=True, pad=True)
            for cell, column, size in zip(
                self._cells, COLUMNS, column_widths(width)
            )
        ]
        return Content(' ' * GAP).join(cells)

    @property
    def _cells(self) -> list[Content]:
        """The text of each cell, in its tone."""
        return [
            Content.styled(text, TONES[tone] if tone else '')
            for text, tone in zip_longest(self._raw_cells, self._tones)
        ]

    def get_optimal_width(self, rules: RulesMap, container_width: int) -> int:
        """The whole width of the container."""
        return container_width

    def get_height(self, rules: RulesMap, width: int) -> int:
        """One line, whatever the width."""
        return 1
