"""The screens of the terminal UI: a widget module, which imports Textual."""

from collections.abc import Sequence

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Header, OptionList

from .models import Line
from .session import Session


class HomeScreen(Screen[None]):
    """The ranked view across the lists, one section per list."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        """The widgets of the screen."""
        yield Header()
        yield LineList()


class LineList(OptionList):
    """The lines of a page, with a cursor on one of them."""

    lines: Sequence[Line] = ()
