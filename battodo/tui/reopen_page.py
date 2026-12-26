"""The question before a reopen. This module imports no Textual."""

from .reopening import Reopening
from .task_page import Entry, QuestionPage


class ReopenPage:
    """What the user confirms before a ticked subtask opens again.

    Parameters
    ----------
    reopening : Reopening
        The reopen, which the answer writes.
    actor : str
        The name that the record gets.
    """

    keys = QuestionPage.keys
    prompt = QuestionPage.prompt

    def __init__(self, reopening: Reopening, actor: str) -> None:
        self._reopening = reopening
        self._actor = actor

    @property
    def heading(self) -> str:
        """What a yes does, without a title: one can read as other words."""
        raise NotImplementedError

    @property
    def entries(self) -> tuple[Entry, ...]:
        """What names the subtask, each task that opens too, and the writer."""
        raise NotImplementedError
