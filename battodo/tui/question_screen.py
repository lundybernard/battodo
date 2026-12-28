"""The question before a write: a widget module, as `screens.py` is."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.content import Content
from textual.events import Key
from textual.widgets import Static

from .key_table import names, said, shown_key
from .page_screen import (
    BlockText,
    FreshScreen,
    KeyFooter,
    TextScroll,
    bound,
    wait_hint,
)
from .question_page import QuestionPage
from .reopen_page import ReopenPage
from .task_page import Block

_PROMPT = 'Press {yes} to confirm, or {no} to go back.'


class QuestionScreen(FreshScreen[bool]):
    """The question of a page. Its answer is True if the user confirms it."""

    BINDINGS: ClassVar[list[BindingType]] = [
        # A click on a key of the footer presses the key. A yes there could
        # stand where the click that opened the question was, so the footer
        # leaves it out.
        bound('yes', 'dismiss(True)', show=False),
        bound('no', 'dismiss'),
    ]

    def __init__(self, page: QuestionPage | ReopenPage) -> None:
        super().__init__()
        self._block = Block(page.heading, page.entries)
        self._keys = Static(Content(said(_PROMPT)), id='keys')

    def compose(self) -> ComposeResult:
        """The widgets of the screen. A long title scrolls."""
        with TextScroll():
            yield BlockText(self._block, id='question')
        yield self._keys
        yield KeyFooter()
        yield self._message_row

    def takes(self, key: Key, *, hurried: bool) -> bool:
        """Whether the question takes `key`.

        A key from before the question showed answers something else, and so
        can a key that confirms, soon after another key.
        """
        return self.is_fresh(key) and not (hurried and key.key in names('yes'))

    def refuse(self, key: Key) -> None:
        """Say how a key that the question did not take can confirm."""
        if key.key in names('yes'):
            pressed = shown_key(key.key)
            hint = self._counted(wait_hint(pressed))
            self._keys.update(Content(hint))
