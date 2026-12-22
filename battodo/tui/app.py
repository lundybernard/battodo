"""The text user interface: the ranked view beside the page of one task."""

from textual.app import App
from textual.screen import Screen

from .session import Session


class TodoApp(App[None]):
    """The application, on the lists of one session."""

    TITLE = 'battodo'
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def get_default_screen(self) -> Screen[None]:
        """The first screen: the ranked view."""
        raise NotImplementedError
