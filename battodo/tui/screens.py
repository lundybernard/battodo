"""The screens of the terminal UI: a widget module, which imports Textual."""

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Header

from .session import Session


class HomeScreen(Screen[None]):
    """The first screen."""

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def compose(self) -> ComposeResult:
        """The widgets of the screen."""
        yield Header()
