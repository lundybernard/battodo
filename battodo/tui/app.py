"""The Textual app of the terminal UI: a widget module, as `screens.py` is."""

from typing import ClassVar

from textual.app import App
from textual.binding import BindingType

from .screens import HomeScreen
from .session import Session
from .text import one_line


class TodoApp(App[None]):
    """The program: the source of a session, and the home screen first."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [('q,ctrl+c', 'quit', 'Quit')]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self.sub_title = one_line(str(session.source_dir))

    def get_default_screen(self) -> HomeScreen:
        """The screen at the bottom of the stack."""
        return HomeScreen(self._session)
