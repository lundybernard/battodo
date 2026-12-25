"""The questions of the terminal UI: a widget module, as `screens.py` is."""

from math import inf
from time import monotonic
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.events import Key
from textual.geometry import Size
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Footer, Static

from .screens import TextScroll, titled_lines
from .task_page import Entry, QuestionPage


class QuestionScreen(Screen[bool]):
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
        self._page = page
        self._shown_at = inf
        self._keys = Static('Press y to confirm, or n to go back.', id='keys')

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield QuestionText(self._page)
        yield self._keys
        yield Footer()

    def on_mount(self) -> None:
        """Take keys from the time at which the question stands painted."""
        self.call_after_refresh(self._take_keys)

    def _take_keys(self) -> None:
        self._shown_at = monotonic()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a `y` that soon follows another key.
        """
        fresh = key.time > self._shown_at
        return fresh and not (hurried and key.key == 'y')

    def refuse(self, key: Key) -> None:
        """Say how a `y` that the question did not take can confirm."""
        if key.key == 'y':
            self._keys.update('Wait a moment, then press y again.')


class QuestionText(Widget):
    """The question, and what it is about.

    A long text goes on below its own start, so no part of it can read as a
    label. This needs a screen of 19 columns: on a smaller one, Textual wraps
    the lines again.
    """

    DEFAULT_CSS = """
    QuestionText {
        height: auto;
    }
    """

    def __init__(self, page: QuestionPage) -> None:
        super().__init__(id='question')
        self._page = page

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        """The count of the lines on a screen of this width."""
        return self._text(width).get_height({}, max(width, 1))

    def render(self) -> Content:
        """The lines at the width of the widget."""
        return self._text(self.content_size.width)

    def _text(self, width: int) -> Content:
        """The heading, then each entry on lines of at most `width` cells."""
        return titled_lines(self._page.heading, self._entries(width))

    def _entries(self, width: int) -> list[Entry]:
        """An entry for each line below the heading."""
        return [
            line
            for entry in self._page.entries
            for line in _wrapped(entry, width)
        ]


def _wrapped(entry: Entry, width: int) -> list[Entry]:
    """An entry as one entry per line, with an indent for its later lines."""
    size = len(entry.mark)
    # A character can take two cells.
    first, *later = Content(entry.text).wrap(max(width - size, 2))
    indented = (Entry(' ' * size, line.plain) for line in later)
    return [Entry(entry.mark, first.plain), *indented]
