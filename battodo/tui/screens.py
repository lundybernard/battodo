"""The screens of the terminal UI: a widget module, which imports Textual.

A widget takes text as `Content`, which reads no markup. A page has passed
each text through the filter.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.css.styles import RulesMap
from textual.events import Key
from textual.message import Message
from textual.screen import Screen
from textual.strip import Strip
from textual.style import Style
from textual.visual import RenderOptions, Visual
from textual.widget import Widget
from textual.widgets import Footer, OptionList, Static
from textual.widgets.option_list import Option

from .closing import Closing
from .models import (
    COLUMNS,
    GAP,
    HomePage,
    Line,
    ListLine,
    ListPage,
    TaskKey,
    column_widths,
    position_after,
    position_of_task,
    with_notices,
)
from .outcome import Outcome
from .session import Session
from .task_page import Entry, TaskPage

# The home screen has no such key, because no screen is below it.
_BACK = Binding('h,escape', 'app.pop_screen', 'Back')


_BOLD = Style(bold=True)
_DIM = Style(dim=True)
_BLOCK_TITLE = Style(bold=True, underline=True)


class PageScreen(Screen[None]):
    """One page of the last read of a session, in the pane of a subclass."""

    _pane: Widget

    DEFAULT_CSS = """
    PageScreen > #title {
        height: 1;
        background: $panel;
        text-align: center;
        text-wrap: nowrap;
        text-overflow: ellipsis;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('r', 'read_again', 'Read again'),
        Binding('J', 'scroll_banner(1)', 'Banner down', show=False),
        Binding('K', 'scroll_banner(-1)', 'Banner up', show=False),
    ]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        """The widgets of the screen."""
        # A screen can close before its widgets are complete, and a `Header`
        # of Textual then ends the program with a traceback.
        yield Static(self._title_line, id='title')
        yield self._pane
        yield Footer()

    @property
    def _title_line(self) -> Content:
        """The name of the program, and the path of the source."""
        return self.app.format_title(self.app.title, self.app.sub_title)

    def on_screen_resume(self) -> None:
        """Show the page: another screen can have read the source again."""
        self.show()

    def action_read_again(self) -> None:
        """Read the source again, and show the page of the new read.

        The read runs here and in no worker: a read waits for no lock, and
        it takes about 20 ms for a journal of 1000 records.
        """
        self._session.read_again()
        self.show()

    def show(self) -> None:
        """Show the page in the pane. Each screen has its own page."""

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen.

        A key can arrive before the screen has its banner.
        """
        for banner in self.query(Banner):
            banner.scroll_relative(y=lines)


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

    BINDINGS: ClassVar[list[BindingType]] = [_BACK]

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


class TaskScreen(PageScreen):
    """One open task: its fields, its description, its subtasks, its notes."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('d', 'close(False)', 'Done'),
        Binding('x', 'close(True)', 'Scratch'),
        _BACK,
    ]

    class Asked(Message):
        """The user asks to close the task that `screen` shows."""

        def __init__(self, screen: 'TaskScreen', closing: Closing) -> None:
            super().__init__()
            self.screen = screen
            self.closing = closing

    _pane: 'TaskPane'

    def __init__(self, session: Session, key: TaskKey) -> None:
        super().__init__(session)
        self._pane = TaskPane()
        self._key = key

    def show(self) -> None:
        """Show the page of the task in the pane."""
        self._pane.show(self._page, self._session.notices)

    @property
    def _page(self) -> TaskPage:
        """The page of the task in the last read."""
        notes = self._session.notes(self._key.task_id)
        return TaskPage(self._session.view, self._key, notes)

    def action_close(self, scratch: bool) -> None:
        """Ask the program for a close, if the task is open."""
        closing = self._page.closing(scratch=scratch)
        if closing:
            self.post_message(self.Asked(self, closing))

    def follow(self, outcome: Outcome) -> None:
        """Show the task in the list that a write found it in."""
        self._key = replace(self._key, list_name=outcome.list_name)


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


class TaskPane(Vertical):
    """A page of one task: its banner, and its text."""

    def __init__(self) -> None:
        super().__init__()
        self._banner = Banner()
        self._text = Static(id='task')

    def compose(self) -> ComposeResult:
        """The widgets of the pane."""
        yield self._banner
        with TextScroll(id='scroll'):
            yield self._text

    def show(self, page: TaskPage, notices: Iterable[str]) -> None:
        """Fill the widgets with `page`, below the notices of a write."""
        self._banner.show(with_notices(notices, page.banner))
        parts = [Content.styled(page.heading, _BOLD)]
        for block in page.blocks:
            parts.append(titled_lines(block.title, block.entries))
        self._text.update(Content('\n\n').join(parts))


def titled_lines(title: str, entries: Iterable[Entry]) -> Content:
    """A title, then each entry with its mark in a style that no text has."""
    lines = [Content.styled(title, _BLOCK_TITLE)]
    for entry in entries:
        mark = Content.styled(entry.mark, _DIM)
        lines.append(mark + Content(entry.text))
    return Content('\n').join(lines)


class TextScroll(VerticalScroll):
    """A text that the keys scroll."""

    DEFAULT_CSS = """
    TextScroll {
        padding: 0 1;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('j', 'scroll_down', 'Down'),
        Binding('k', 'scroll_up', 'Up'),
        Binding('g', 'scroll_home', 'First'),
        Binding('G', 'scroll_end', 'Last'),
    ]


class Banner(VerticalScroll, can_focus=False):
    """The warnings and the refusal of a page. It is empty without one."""

    DEFAULT_CSS = """
    Banner {
        height: auto;
        max-height: 50%;
        padding: 0 1;
        background: $warning-muted;
        color: $text-warning;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self._text = Static(id='banner')

    def compose(self) -> ComposeResult:
        """The widgets of the banner."""
        yield self._text

    def show(self, text: str) -> None:
        """Show `text`, or take no room without one."""
        self._text.update(Content(text))
        self._text.display = bool(text)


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
        return Content.styled(line.text, _BOLD if line.heading else _DIM)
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
