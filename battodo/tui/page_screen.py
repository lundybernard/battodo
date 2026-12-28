"""The parts that the screens of the terminal UI share.

This is a widget module, as `screens.py` is.
"""

from collections.abc import Iterable, Iterator
from math import inf
from time import monotonic
from typing import ClassVar, NamedTuple, TypeVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.content import Content
from textual.events import Event
from textual.geometry import Offset, Size
from textual.message import Message
from textual.screen import Screen
from textual.selection import Selection
from textual.style import Style
from textual.widget import Widget
from textual.widgets import Footer, Static

from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
from .history_page import INDENT
from .key_table import TABLE
from .outcome import Outcome
from .reopening import Reopening
from .session import Session
from .task_page import Entry

T = TypeVar('T')


def bound(row: str, action: str, *, show: bool = True) -> Binding:
    """The binding of `action` to the keys of a row of the key table.

    The name of the row is the id of the binding. A row without a key that can
    change gives its fixed keys.
    """
    act = TABLE[row]
    keys = ','.join(act.keys or act.fixed)
    return Binding(keys, action, act.label, show=show, id=row)


# The home screen has no such key, because no screen is below it.
BACK = bound('back', 'app.pop_screen')
# Each page names it last, so that it has the same place in every footer.
HELP = bound('help', 'help')
WAIT_TO_ADD = 'Wait a moment, then press {add} again.'
# The style of each kind of text inside a widget: the heading of a list or a
# task, the count of the rest of a list, the mark before an entry, the title
# of a block, the day, the headline and the writer of an event, and a due date
# that has passed. A string can name a colour of the theme. A colour needs its
# own background, or the cursor line can hide it. `auto` is white on a dark
# background, and black on a light one.
TONES: dict[str, Style | str] = {
    'heading': Style(bold=True),
    'rest': Style(dim=True),
    'mark': Style(dim=True),
    'block title': Style(bold=True, underline=True),
    'event day': Style(dim=True),
    'event headline': Style(bold=True),
    'event writer': Style(dim=True),
    'late': 'auto on $error-muted',
}


class FreshScreen(Screen[T]):
    """A screen that knows the keys from before it showed."""

    _shown_at = inf

    def on_mount(self) -> None:
        """Take keys from the time at which the screen stands painted."""
        self.call_after_refresh(self._take_keys)

    def _take_keys(self) -> None:
        self._shown_at = monotonic()

    def is_fresh(self, event: Event) -> bool:
        """Whether the user saw the screen before the event."""
        return event.time > self._shown_at


class PageScreen(FreshScreen[None]):
    """One page of the last read of a session, in the pane of a subclass."""

    # What the help calls the page: a name in `help_page.py`.
    kind: ClassVar[str]
    _pane: Widget

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('read_again', 'read_again'),
        bound('banner_down', 'scroll_banner(1)', show=False),
        bound('banner_up', 'scroll_banner(-1)', show=False),
    ]

    class AddAsked(Message):
        """The user asks for the form of a new task, on `screen`."""

        def __init__(self, screen: 'PageScreen', addition: Addition) -> None:
            super().__init__()
            self.screen = screen
            self.addition = addition

    class EditAsked(Message):
        """The user asks for the form of an edit, on `screen`."""

        def __init__(self, screen: 'PageScreen', edit: Edit) -> None:
            super().__init__()
            self.screen = screen
            self.edit = edit

    class NoteAsked(Message):
        """The user asks for the form of a new note, on `screen`."""

        def __init__(
            self, screen: 'PageScreen', annotation: Annotation
        ) -> None:
            super().__init__()
            self.screen = screen
            self.annotation = annotation

    class Asked(Message):
        """The user asks on `screen` to close a task."""

        def __init__(self, screen: 'PageScreen', closing: Closing) -> None:
            super().__init__()
            self.screen = screen
            self.closing = closing

    class Ticked(Asked):
        """The user ticks a subtask on `screen`."""

    class ReopenAsked(Message):
        """The user asks on `screen` to open a ticked subtask again."""

        def __init__(self, screen: 'PageScreen', reopening: Reopening) -> None:
            super().__init__()
            self.screen = screen
            self.reopening = reopening

    class HelpAsked(Message):
        """The user asks for the keys of `screen`."""

        def __init__(self, screen: 'PageScreen') -> None:
            super().__init__()
            self.screen = screen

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

    def follow(self, outcome: Outcome) -> None:
        """Go to what a write changed. Each screen has its own way.

        The tick of a last subtask asks the user first.
        """
        if isinstance(outcome.asks, Closing):
            self.post_message(self.Asked(self, outcome.asks))

    def action_help(self) -> None:
        """Ask the program for the keys of the page."""
        self.post_message(self.HelpAsked(self))

    def action_scroll_banner(self, lines: int) -> None:
        """Scroll a banner that is longer than its part of the screen.

        A key can arrive before the screen has its banner.
        """
        for banner in self.query(Banner):
            banner.scroll_relative(y=lines)


def titled_lines(title: str, entries: Iterable[Entry]) -> Content:
    """A title, then each entry on a line of its own."""
    lines = [Content.styled(title, TONES['block title'])]
    lines += [marked_line(entry) for entry in entries]
    return Content('\n').join(lines)


def marked_line(entry: Entry) -> Content:
    """An entry, with its mark in a style that no text has."""
    return Content.styled(entry.mark, TONES['mark']) + Content(entry.text)


class TextScroll(VerticalScroll):
    """A text that the keys scroll."""

    BINDINGS: ClassVar[list[BindingType]] = [
        bound('down', 'scroll_down'),
        bound('up', 'scroll_up'),
        bound('first', 'scroll_home'),
        bound('last', 'scroll_end'),
    ]


class Banner(VerticalScroll, can_focus=False):
    """The warnings and the refusal of a page. It is empty without one."""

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


class IndentedText(Widget):
    """Lines that go on behind an indent where the screen is too narrow.

    So no part of a stored text starts where a line of the page starts.
    """

    def __init__(
        self, lines: Iterable[Content], classes: str | None = None
    ) -> None:
        super().__init__(classes=classes)
        # `wrap` puts spaces for a tab, so a place on the screen counts them.
        self._lines = tuple(line.expand_tabs() for line in lines)

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """Each line on as many lines as it needs at this width."""
        return Content('\n').join(row.shown for row in self._rows(width))

    def _rows(self, width: int) -> Iterator['_Row']:
        """The parts of each line at this width."""
        # A character can take two cells.
        room = max(width - len(INDENT), 2)
        for y, line in enumerate(self._lines):
            end = 0
            for part in line.wrap(room):
                # The wrap leaves out the spaces before a part.
                text = part.plain.rstrip()
                start = line.plain.index(text, end)
                end = start + len(text)
                yield _Row(part, Offset(start, y))

    def get_selection(self, selection: Selection) -> tuple[str, str]:
        """The selected part of the lines, as they are before the wrap."""
        start, end = (
            None if place is None else self._unwrapped(place)
            for place in selection
        )
        return Selection(start, end).extract(self._unwrapped_text), '\n'

    def _unwrapped(self, place: Offset) -> Offset:
        """Where a place on the screen stands in the lines.

        A selection stays when the screen gets wider, so its place can stand
        below the last row. It is then the end of the lines.
        """
        if place.y < len(self._shown_rows):
            return self._shown_rows[place.y].unwrapped(place.x)
        return Offset(len(self._lines[-1]), len(self._lines) - 1)

    @property
    def _shown_rows(self) -> list['_Row']:
        """The rows at the width of the widget."""
        return list(self._rows(self.content_size.width))

    @property
    def _unwrapped_text(self) -> str:
        """The lines as they are before the wrap."""
        return '\n'.join(line.plain for line in self._lines)


class _Row(NamedTuple):
    """A part of a line, and where it starts in the lines."""

    part: Content
    start: Offset

    @property
    def shown(self) -> Content:
        """The part, behind the indent where it does not start its line."""
        return self.part.pad_left(self._indent)

    @property
    def _indent(self) -> int:
        """The size of the indent: the first part of a line has none."""
        return len(INDENT) if self.start.x else 0

    def unwrapped(self, x: int) -> Offset:
        """Where the character `x` of the row stands in the lines.

        A selection stays when the screen gets narrower, so `x` can stand
        behind the row. It is then the end of the row.
        """
        place = min(max(x - self._indent, 0), len(self.part))
        return self.start + (place, 0)
