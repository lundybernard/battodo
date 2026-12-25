"""The questions of the terminal UI: a widget module, as `screens.py` is."""

from textual.screen import Screen

from .task_page import QuestionPage


class QuestionScreen(Screen[bool]):
    """The question before a close. Only `y` answers it with True."""

    def __init__(self, page: QuestionPage) -> None:
        super().__init__()
        self._page = page
