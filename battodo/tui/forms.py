"""The questions of the terminal UI: a widget module, as `screens.py` is."""

from math import inf
from time import monotonic
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.events import Key
from textual.screen import Screen
from textual.widgets import Footer, Static

from .screens import TextScroll, titled_lines
from .task_page import QuestionPage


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
            yield Static(self._text, id='question')
        yield self._keys
        yield Footer()

    @property
    def _text(self) -> Content:
        """The question, and what it is about."""
        return titled_lines(self._page.heading, self._page.entries)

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
