"""The screens of the terminal UI: a widget module, which imports Textual."""

from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import BindingType
from textual.widgets import Header

from .session import Session
from .text import one_line


class TodoApp(App[None]):
    """One header, which shows the source of a session."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False
    BINDINGS: ClassVar[list[BindingType]] = [('q,ctrl+c', 'quit', 'Quit')]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.sub_title = one_line(str(session.source_dir))

    def compose(self) -> ComposeResult:
        """The widgets of the screen."""
        yield Header()
