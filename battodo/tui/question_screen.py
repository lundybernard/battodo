"""The question before a close: a widget module, as `screens.py` is."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.content import Content
from textual.events import Key
from textual.widgets import Footer, Static

from .forms import BlockText
from .page_screen import FreshScreen, TextScroll
from .task_page import Block, QuestionPage


class QuestionScreen(FreshScreen[str]):
    """The question of a page. Its answer is the key that confirms, if any."""

    DEFAULT_CSS = """
    QuestionScreen > #keys {
        height: 1;
        padding: 0 1;
        text-style: bold;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding('n,escape', 'dismiss', 'No'),
    ]

    def __init__(self, page: QuestionPage) -> None:
        super().__init__()
        self._page = page
        self._block = Block(page.heading, page.entries)
        self._keys = Static(Content(page.prompt), id='keys')
        # Textual has no public hook for the keys of one screen object.
        for key in page.keys:
            # A click on a key of the footer presses the key. A `y` there
            # could stand where the click that opened the question was, so
            # the binding has no description, and the footer leaves it out.
            self._bindings.bind(key, f"dismiss('{key}')")

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield BlockText(self._block, id='question')
        yield self._keys
        yield Footer()

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a key that confirms, soon after another key.
        """
        return self.is_fresh(key) and not (
            hurried and key.key in self._page.keys
        )

    def refuse(self, key: Key) -> None:
        """Say how a key that the question did not take can confirm."""
        if key.key in self._page.keys:
            hint = f'Wait a moment, then press {key.key} again.'
            self._keys.update(Content(hint))
