"""The screens of the terminal UI: a widget module, which imports Textual."""

from textual.app import App

from .session import Session


class TodoApp(App[None]):
    """One header, which shows the source of a session."""

    def __init__(self, session: Session) -> None:
        raise NotImplementedError
