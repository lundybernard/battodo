"""The parts that the screens of the terminal UI share.

This is a widget module, as `screens.py` is.
"""

from collections.abc import Iterable
from math import inf
from time import monotonic
from typing import ClassVar, TypeVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import VerticalScroll
from textual.content import Content
from textual.events import Event
from textual.message import Message
from textual.screen import Screen
from textual.style import Style
from textual.widget import Widget
from textual.widgets import Footer, Static

from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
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
