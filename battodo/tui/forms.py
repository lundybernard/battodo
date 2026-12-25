"""The questions of the terminal UI: a widget module, as `screens.py` is."""

from math import inf
from time import monotonic
from typing import ClassVar, TypeVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.events import Event, Key
from textual.geometry import Size
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Static

from .screens import TextScroll, titled_lines
from .task_page import Block, Entry, QuestionPage

T = TypeVar('T')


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


class QuestionScreen(FreshScreen[bool]):
    """The question before a close. Only `y` answers it with True."""

    DEFAULT_CSS = """
    QuestionScreen > #keys {
        height: 1;
        padding: 0 1;
        text-style: bold;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        # A click on a key of the footer presses the key. A `y` there could
        # stand where the click that opened the question was.
        Binding('y', 'dismiss(True)', 'Yes', show=False),
        Binding('n,escape', 'dismiss(False)', 'No'),
    ]

    def __init__(self, page: QuestionPage) -> None:
        super().__init__()
        self._block = Block(page.heading, page.entries)
        self._keys = Static('Press y to confirm, or n to go back.', id='keys')

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield BlockText(self._block, id='question')
        yield self._keys
        yield Footer()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a `y` that soon follows another key.
        """
        return self.is_fresh(key) and not (hurried and key.key == 'y')

    def refuse(self, key: Key) -> None:
        """Say how a `y` that the question did not take can confirm."""
        if key.key == 'y':
            self._keys.update('Wait a moment, then press y again.')


class FormScreen(FreshScreen[None]):
    """The form for a new task."""


class BlockText(Widget):
    """The title of a block, and its entries.

    A long text goes on below its own start, so no part of it can read as a
    label. This needs a screen of 19 columns: on a smaller one, Textual wraps
    the lines again.
    """

    DEFAULT_CSS = """
    BlockText {
        height: auto;
    }
    """

    def __init__(self, block: Block, id: str) -> None:
        super().__init__(id=id)
        self._block = block

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """The title, then each entry on lines of at most `width` cells."""
        return titled_lines(self._block.title, self._entries(width))

    def _entries(self, width: int) -> list[Entry]:
        """An entry for each line below the title."""
        return [
            line
            for entry in self._block.entries
            for line in _wrapped(entry, width)
        ]


def _wrapped(entry: Entry, width: int) -> list[Entry]:
    """An entry as one entry per line, with an indent for its later lines."""
    size = len(entry.mark)
    # A character can take two cells.
    first, *later = Content(entry.text).wrap(max(width - size, 2))
    indented = (Entry(' ' * size, line.plain) for line in later)
    return [Entry(entry.mark, first.plain), *indented]
