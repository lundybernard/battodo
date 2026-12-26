"""The screens of lines: a widget module, which imports Textual.

A widget takes text as `Content`, which reads no markup. A page has passed
each text through the filter.
"""

from collections.abc import Iterable, Sequence
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.content import Content
from textual.css.styles import RulesMap
from textual.events import Key
from textual.message import Message
from textual.strip import Strip
from textual.style import Style
from textual.visual import RenderOptions, Visual
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from .models import (
    COLUMNS,
    GAP,
    HomePage,
    Line,
    ListLine,
    ListPage,
    column_widths,
    position_after,
    position_of_task,
    with_notices,
)
from .page_screen import BACK, BOLD, DIM, Banner, PageScreen
from .session import Session
from .task_screen import TaskScreen


class LineScreen(PageScreen):
    """A page of lines. The user can add a task to a list of the page."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding('o', 'add', 'New')]

    class Asked(Message):
        """The user asks for the form of a new task, on `screen`."""

        def __init__(self, screen: 'LineScreen', list_name: str) -> None:
            super().__init__()
            self.screen = screen
            self.list_name = list_name

    _pane: 'LinePane'

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self._pane = LinePane()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the screen takes `key`.

        An `o` that soon follows another key can be a letter of a text.
        """
        return not (hurried and key.key == 'o')

    def refuse(self, key: Key) -> None:
        """Say how an `o` that the screen did not take can open the form."""
        self._pane.show_hint()

    def action_add(self) -> None:
        """Ask the program for the form, if there is a list for the task."""
        if self._target is not None:
            self.post_message(self.Asked(self, self._target))

    @property
    def _target(self) -> str | None:
        """The name of the list that a new task goes to."""
        return self._pane.list_name

    def point(self, task_id: str) -> None:
        """Show the page of a new read, with the cursor on a task of it."""
        self.show()
        self._pane.point(task_id)

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        """Open what the line under the cursor names.

        A second key press can arrive before the new screen does, and it
        opens nothing.
        """
        # The list can show other lines than at the key press, so the position
        # in the event can name a wrong line. The option holds its line.
        if self.is_active and isinstance(event.option, LineOption):
            self._open(event.option.line)

    def _open(self, line: Line) -> None:
        """Open the list or the task that `line` names."""
        if isinstance(line, ListLine):
            self.app.push_screen(ListScreen(self._session, line.list_name))
        else:
            self.app.push_screen(TaskScreen(self._session, line.key))


class HomeScreen(LineScreen):
    """The ranked view across the lists, one section per list."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # A longer word moves the last key out of a footer of 80 columns.
        Binding('a', 'every_list', 'All')
    ]

    _every_list = False

    def show(self) -> None:
        """Show the home page in the pane."""
        page = HomePage(self._session.view, every_list=self._every_list)
        self._pane.show(page, self._session.notices)

    def action_every_list(self) -> None:
        """Show each list that the view leaves out too, or hide it again."""
        self._every_list = not self._every_list
        self.show()


class ListScreen(LineScreen):
    """One list in full, parked or not."""

    BINDINGS: ClassVar[list[BindingType]] = [BACK]

    def __init__(self, session: Session, list_name: str) -> None:
        super().__init__(session)
        self._list_name = list_name

    @property
    def _target(self) -> str:
        """The list of the screen, also where it has no line."""
        return self._list_name

    def show(self) -> None:
        """Show the page of the list in the pane."""
        page = ListPage(self._session.view, self._list_name)
        self._pane.show(page, self._session.notices)


class LinePane(Vertical):
    """A page of lines: its banner, its heading, and its table."""

    DEFAULT_CSS = """
    LinePane > Static {
        padding: 0 1;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    LinePane > #hint {
        background: $warning-muted;
        color: $text-warning;
    }
    LinePane > #heading {
        text-style: bold;
    }
    LinePane > #columns {
        color: $text-muted;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self._hint = Static('Wait a moment, then press o again.', id='hint')
        self._heading = Static(id='heading')
        self._note = Static(id='note')
        self._lines = LineList()

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        yield self._hint
        yield self._heading
        yield Static(CellRow(column.name for column in COLUMNS), id='columns')
        yield self._note
        yield self._lines

    def show(self, page: HomePage | ListPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        self._hint.display = False
        self._heading.update(Content(page.heading))
        self._note.update(Content(page.note))
        self._note.display = bool(page.note)
        self._lines.show(page.lines)

    def show_hint(self) -> None:
        """Show the hint of an early `o`, until the pane shows a page again."""
        self._hint.display = True
        self._lines.reveal()

    @property
    def list_name(self) -> str | None:
        """The name of the list under the cursor, or None without a line."""
        return self._lines.line.list_name if self._lines.line else None

    def point(self, task_id: str) -> None:
        """Put the cursor on the line of a task, if a line shows it."""
        self._lines.point(task_id)


class LineList(OptionList):
    """The lines of a page, with a cursor on one of them."""

    DEFAULT_CSS = """
    LineList, LineList:focus {
        height: 1fr;
        border: none;
        padding: 0 1;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('j', 'cursor_down', 'Down'),
        Binding('k', 'cursor_up', 'Up'),
        Binding('g', 'first', 'First'),
        Binding('G', 'last', 'Last'),
        Binding('l', 'select', 'Open'),
    ]

    def show(self, lines: Sequence[Line]) -> None:
        """Show `lines`, and keep the cursor on its line."""
        position = self._position_in(lines)
        self.set_options(LineOption(line) for line in lines)
        self.highlighted = position
        self.reveal()

    def reveal(self) -> None:
        """Scroll to the cursor, after a line above has changed the height."""
        self.call_after_refresh(self.scroll_to_highlight)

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
        return Content.styled(line.text, BOLD if line.heading else DIM)
    return CellRow(line.cells)


class CellRow(Visual):
    """One cell for each of COLUMNS, on one line of the width it gets."""

    def __init__(self, cells: Iterable[str]) -> None:
        self._cells = list(cells)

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
            Content(cell).right(size, ellipsis=True)
            if column.right
            else Content(cell).truncate(size, ellipsis=True, pad=True)
            for cell, column, size in zip(
                self._cells, COLUMNS, column_widths(width)
            )
        ]
        return Content(' ' * GAP).join(cells)

    def get_optimal_width(self, rules: RulesMap, container_width: int) -> int:
        """The whole width of the container."""
        return container_width

    def get_height(self, rules: RulesMap, width: int) -> int:
        """One line, whatever the width."""
        return 1
